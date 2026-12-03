"""Research ledger within Atlas, with immutable, content-bound checkpoints.

L0 deterministic validation; interpretation and skeptical review are explicit
owner submissions. No model, paid provider, autonomous tool or second store.
"""

import json
import threading
from dataclasses import asdict

from sqlalchemy.orm import Session

from app import atlas, schemas
from app.config import get_settings
from app.models import AtlasEntry, LibraryItem
from app.services import permission_center
from app.services import scientific_sources as sources

_LOCK = threading.RLock()  # Single desktop backend process; see operating limits.
FORMAT = "echo-scientific-v1"


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def guard(db, confirmed, *permissions):
    if not get_settings().scientific_research_enabled:
        raise PermissionError("Scientific research is disabled")
    for key in permissions:
        decision = permission_center.check(db, key)
        if not decision.allowed or (decision.needs_confirmation and not confirmed):
            raise PermissionError(decision.reason)


def decode(entry: AtlasEntry, kind=None) -> dict:
    if entry.status != "active" or entry.outdated:
        raise ValueError("Research record is inactive")
    value = json.loads(entry.content)
    contracts = {"case": schemas.ResearchCaseCreate, "source": schemas.ResearchSourceCreate,
                 "evidence": schemas.ResearchEvidenceCreate, "judgment": schemas.ResearchJudgmentCreate,
                 "review": schemas.ResearchReviewCreate, "discovery": schemas.ResearchDiscoveryRequest}
    if (not isinstance(value, dict) or set(value) != {"format", "kind", "operation_key", "case_id", "data"}
            or value.get("format") != FORMAT or value.get("kind") not in contracts
            or (kind and value["kind"] != kind) or not isinstance(value["data"], dict)):
        raise ValueError("Not the requested research record")
    if (entry.source != "scientific_research" or value["case_id"] != entry.project_id
            or (value["kind"] == "case") != (entry.project_id is None)
            or {"id", "recorded_at", "operation_key", "confirmed"} & value["data"].keys()):
        raise ValueError("Research record envelope mismatch")
    contracts[value["kind"]].model_validate({"operation_key": value["operation_key"], **value["data"]})
    reference = f"research:v1:{entry.project_id or 'root'}:{value['kind']}:{value['operation_key']}"
    if entry.source_reference != reference:
        raise ValueError("Research record provenance mismatch")
    return {**value, "id": entry.id, "recorded_at": entry.created_at.isoformat()}


def case(db, case_id):
    entry = db.get(AtlasEntry, case_id)
    if entry is None:
        raise ValueError("Research case not found")
    return decode(entry, "case")


def _records(db, case_id):
    case(db, case_id)
    entries = db.query(AtlasEntry).filter_by(project_id=case_id, source="scientific_research").all()
    return sorted((decode(e) for e in entries), key=lambda x: (x["kind"], x["operation_key"]))


def append(db, case_id, kind, key, data):
    reference = f"research:v1:{case_id or 'root'}:{kind}:{key}"
    value = {"format": FORMAT, "kind": kind, "operation_key": key, "case_id": case_id, "data": data}
    content = canonical(value)
    if len(content) > 40_000:
        raise ValueError("Research record size limit exceeded")
    with _LOCK:
        existing = db.query(AtlasEntry).filter_by(source_reference=reference).all()
        if existing:
            if len(existing) != 1 or existing[0].content != content:
                raise ValueError("Research operation key conflicts with existing content")
            return decode(existing[0])
        entry = atlas.create_entry(db, schemas.AtlasEntryCreate(
            content=content, epistemic_status="Narrative", memory_type="project",
            category="project", tags=["scientific_research", kind], confidence=0,
            source="scientific_research", source_type="manual_verification" if kind == "review" else "web_source",
            source_reference=reference, project_id=case_id, retention_policy="manual_only",
        ))
        return decode(entry)


def create_case(db: Session, request: schemas.ResearchCaseCreate):
    guard(db, request.confirmed, "memory_write")
    return append(db, None, "case", request.operation_key,
                  request.model_dump(exclude={"operation_key", "confirmed"}))


def add_source(db: Session, case_id, request: schemas.ResearchSourceCreate):
    guard(db, request.confirmed, "memory_write", "file_read", "file_write", "web_search")
    with _LOCK:
        records = _records(db, case_id)
        for record in records:
            if record["kind"] == "source" and record["operation_key"] == request.operation_key:
                if record["data"]["identifier"] != request.identifier:
                    raise ValueError("Research source key conflicts with existing request")
                _source(db, records, record["id"])
                return record
        item, _cached = sources.retrieve(db, request.identifier)
        return append(db, case_id, "source", request.operation_key,
                      {"library_id": item.id, **item.metadata_json})


def discover(db, case_id, request: schemas.ResearchDiscoveryRequest):
    guard(db, request.confirmed, "memory_write", "web_search")
    records = _records(db, case_id)
    for record in records:
        if record["kind"] == "discovery" and record["operation_key"] == request.operation_key:
            if record["data"]["query"] != request.query or record["data"]["max_results"] != request.max_results:
                raise ValueError("Research discovery key conflicts with existing request")
            return record
    if not get_settings().web_search_enabled:
        raise PermissionError("Existing SearXNG search must be explicitly enabled")
    from app.web_search import searxng_search

    outcome = searxng_search(request.query + " site:arxiv.org", max_results=request.max_results)
    return append(db, case_id, "discovery", request.operation_key,
                  {"query": request.query, "max_results": request.max_results,
                   "results": [asdict(r) for r in outcome.results[:request.max_results]],
                   "failure": "Existing search unavailable" if outcome.failure_reason else None,
                   "trust": "Untrusted discovery hints only; original pinned papers must be retrieved separately"})


def _source(db, records, source_id):
    record = next((r for r in records if r["id"] == source_id and r["kind"] == "source"), None)
    if not record:
        raise ValueError("Source does not belong to this case")
    item = db.get(LibraryItem, record["data"]["library_id"])
    if item is None:
        raise ValueError("Source Library artifact missing")
    info, pages = sources.load(item)
    if record["data"] != {"library_id": item.id, **info}:
        raise ValueError("Atlas and Library provenance disagree")
    return pages


def _check_quote(data, pages):
    page = data["page"]
    quote = " ".join(data["quote"].split())
    if page < 1 or page > len(pages) or len(quote) < 10 or quote not in pages[page - 1]:
        raise ValueError("Evidence quote not found on original PDF page")


def add_evidence(db, case_id, request: schemas.ResearchEvidenceCreate):
    guard(db, request.confirmed, "memory_write", "file_read")
    data = request.model_dump(exclude={"operation_key", "confirmed"})
    _check_quote(data, _source(db, _records(db, case_id), request.source_id))
    return append(db, case_id, "evidence", request.operation_key, data)


def dossier(db, case_id):
    guard(db, False)
    root, records = case(db, case_id), _records(db, case_id)
    # Reviews bind this exact snapshot; adding new sources/evidence invalidates
    # prior acceptance. Atlas modifications likewise change the snapshot hash.
    core = {"case": root, "records": [r for r in records if r["kind"] != "review"]}
    sha = sources.digest(canonical(core).encode())
    reviews = [r for r in records if r["kind"] == "review"]
    current = sorted((r for r in reviews if r["data"]["dossier_sha256"] == sha),
                     key=lambda r: (r["recorded_at"], r["id"]))
    return {**core, "sha256": sha, "reviews": reviews,
            "review_current": bool(current and current[-1]["data"]["result"] == "accepted_with_limitations"),
            "verification_scope": "Traceability only; studies and owner interpretations are not certified true"}


def verify(db, case_id, confirmed):
    guard(db, confirmed, "file_read")
    records = _records(db, case_id)
    papers = {r["id"]: _source(db, records, r["id"]) for r in records if r["kind"] == "source"}
    for record in records:
        if record["kind"] == "evidence":
            data = record["data"]
            if data["source_id"] not in papers:
                raise ValueError("Evidence source missing")
            _check_quote(data, papers[data["source_id"]])
    return {"source_count": len(papers), "evidence_count": sum(r["kind"] == "evidence" for r in records),
            "sha256": dossier(db, case_id)["sha256"], "checks": "original metadata, artifact hashes, page quotes"}


def add_judgment(db, case_id, request: schemas.ResearchJudgmentCreate):
    guard(db, request.confirmed, "memory_write", "file_read")
    verify(db, case_id, request.confirmed)
    records = _records(db, case_id)
    evidence = {r["id"]: r["data"] for r in records if r["kind"] == "evidence"}
    if not request.contradicting and not request.missing_contradiction_reason:
        raise ValueError("Document unsuccessful contradictory-evidence search; never fabricate evidence")
    for ids, relation in ((request.supporting, "supports"), (request.contradicting, "contradicts")):
        if len(set(ids)) != len(ids) or any(i not in evidence or evidence[i]["relation"] != relation for i in ids):
            raise ValueError("Judgment evidence missing, duplicated or incorrectly classified")
    if set(request.supporting) & set(request.contradicting):
        raise ValueError("Evidence cannot both support and contradict the same case")
    data = request.model_dump(exclude={"operation_key", "confirmed"})
    data["epistemic_note"] = "Owner interpretation; confidence is justified judgment, not model consensus or empirical certification"
    return append(db, case_id, "judgment", request.operation_key, data)


def add_review(db, case_id, request: schemas.ResearchReviewCreate):
    guard(db, request.confirmed, "memory_write", "file_read")
    verify(db, case_id, request.confirmed)
    snapshot = dossier(db, case_id)
    if request.reviewer.strip().casefold() == snapshot["case"]["data"]["author"].strip().casefold():
        raise ValueError("A separate reviewer execution is required")
    if request.dossier_sha256 != snapshot["sha256"]:
        raise ValueError("Review refers to a stale dossier")
    if not any(r["kind"] == "judgment" for r in snapshot["records"]):
        raise ValueError("Review requires an explicit judgment")
    data = request.model_dump(exclude={"operation_key", "confirmed"})
    data["independence"] = "Execution reference is owner-attested, not cryptographic multi-user identity; criticism is not empirical evidence"
    return append(db, case_id, "review", request.operation_key, data)
