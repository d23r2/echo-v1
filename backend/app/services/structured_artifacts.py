"""Bounded editable reports on existing receipts, Library and Atlas research.

No discovery/network/model calls. Export is explicit, content addressed and never
automatically replay-safe. Private single-process storage is the trust boundary.
"""
import hashlib
import json
import re
import stat
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from app import library
from app.config import get_settings
from app.models import AtlasEntry, LibraryItem
from app.providers.base import check_execution_deadline
from app.services import calculation_receipts as arithmetic
from app.services import mathematical_execution as mathematics
from app.services import permission_center
from app.services import report_preview as reports

CONTRACT = "structured-artifact/1"
MAX_OUTPUT = 262144
SOURCE = "structured_artifact"
_HEX = re.compile(r"[0-9a-f]{64}\Z")


class ArtifactFailure(ValueError):
    def __init__(self):
        super().__init__("Artifact validation, authority or integrity check failed.")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def source_fingerprint(revisions):
    services = Path(__file__).parent
    dependencies = {p.name: _sha(p.read_bytes().replace(b"\r\n", b"\n")) for p in
                    (services / "scientific_research.py", services / "scientific_sources.py",
                     services.parent / "library.py")}
    return _sha(arithmetic.canonical({"contract": CONTRACT, "dependencies": revisions,
        "citation_library_sources": dependencies,
        "source": _sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))}))


def _parse(raw):
    if type(raw) is not str or len(raw) > 4000:
        raise ArtifactFailure()
    try:
        if len(raw.encode("utf-8")) > 4000:
            raise ArtifactFailure()
        doc = json.loads(raw, object_pairs_hook=reports._object)
        if type(doc) is not dict or set(doc) != {"report", "mathematics", "citations"}:
            raise ArtifactFailure()
        if type(doc["report"]) is not dict or type(doc["report"].get("rows")) is not list:
            raise ArtifactFailure()
        if len(doc["report"]["rows"]) > 10 or type(doc["citations"]) is not list or len(doc["citations"]) > 4:
            raise ArtifactFailure()
        seen = set()
        for ref in doc["citations"]:
            if (type(ref) is not dict or set(ref) != {"evidence_id", "content_sha256"}
                    or type(ref["evidence_id"]) is not str or not 1 <= len(ref["evidence_id"]) <= 80
                    or type(ref["content_sha256"]) is not str or not _HEX.fullmatch(ref["content_sha256"])
                    or ref["evidence_id"] in seen):
                raise ArtifactFailure()
            seen.add(ref["evidence_id"])
        return doc
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise ArtifactFailure() from None


def preview(request, *, expected_revision, revisions):
    check_execution_deadline()
    if (type(request) is not dict or set(request) != {"artifact_json"}
            or expected_revision != source_fingerprint(revisions)):
        raise ArtifactFailure()
    doc = _parse(request["artifact_json"])
    # Compact editable source is a bounded string projection for Task13 composition.
    source_json = arithmetic.canonical(doc).decode()
    if len(source_json.encode()) > 4000:
        raise ArtifactFailure()
    report = json.loads(arithmetic.canonical(doc["report"]))
    proof, values, used = None, [], []
    if doc["mathematics"] is not None:
        proof = mathematics.calculate(doc["mathematics"], expected_revision=revisions["math"],
                                      calculation_revision=revisions["decimal"])
        if not mathematics.verify(doc["mathematics"], proof, expected_revision=revisions["math"],
                                  calculation_revision=revisions["decimal"]):
            raise ArtifactFailure()
        result = json.loads(proof["result_json"])
        values = result if type(result) is list else [result]
    for r, row in enumerate(report["rows"]):
        if type(row) is not list:
            raise ArtifactFailure()
        for c, value in enumerate(row):
            if type(value) is dict and set(value) == {"math_index"}:
                i = value["math_index"]
                if type(i) is not int or not 0 <= i < len(values):
                    raise ArtifactFailure()
                row[c] = values[i]
                used.append({"row": r, "column": c, "index": i})
    if proof is not None and not used:
        raise ArtifactFailure()
    rendered = reports.preview({"report_json": arithmetic.canonical(report).decode()},
                              expected_revision=revisions["report"], calculation_revision=revisions["decimal"])
    core = {"contract": CONTRACT, "implementation_revision": expected_revision,
            "artifact_json": source_json, "preview": rendered, "mathematics": proof,
            "math_cells": used, "citations": "pending_local_original_source_validation",
            "claims": "supplied_unverified"}
    output = {**core, "receipt_sha256": _sha(arithmetic.canonical(core))}
    if len(arithmetic.canonical(output)) > MAX_OUTPUT:
        raise ArtifactFailure()
    check_execution_deadline()
    return output


def verify(request, output, *, expected_revision, revisions):
    try:
        _bounded(output)
        return arithmetic.canonical(output) == arithmetic.canonical(
            preview(request, expected_revision=expected_revision, revisions=revisions))
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
        return False


def _bounded(value, depth=0, budget=None):
    budget = [MAX_OUTPUT, 32768] if budget is None else budget
    budget[1] -= 1
    if depth > 20 or budget[1] < 0:
        raise ArtifactFailure()
    if type(value) is str:
        if len(value) > MAX_OUTPUT:
            raise ArtifactFailure()
        budget[0] -= len(value.encode()) + 2
    elif type(value) is dict:
        for k, v in value.items():
            if type(k) is not str:
                raise ArtifactFailure()
            _bounded(k, depth + 1, budget)
            _bounded(v, depth + 1, budget)
    elif type(value) is list:
        for v in value:
            _bounded(v, depth + 1, budget)
    elif value is None or type(value) is bool:
        budget[0] -= 5
    elif type(value) is int and value.bit_length() <= 64:
        budget[0] -= 24
    else:
        raise ArtifactFailure()
    if budget[0] < 0:
        raise ArtifactFailure()


def _permissions(db):
    # Called only from the confirmation-required host tool (including replay's
    # verifier). Both decisions are refreshed; no new permission system.
    db.expire_all()
    for key in ("file_write", "file_read"):
        if not permission_center.check(db, key).allowed:
            raise ArtifactFailure()


def _citations(db, refs):
    from app.services import scientific_research as research

    if refs and not get_settings().scientific_research_enabled:
        raise ArtifactFailure()
    citations = []
    for ref in refs:
        check_execution_deadline()
        entry = db.get(AtlasEntry, ref["evidence_id"])
        if entry is None or len(entry.content) > 40000 or _sha(entry.content.encode()) != ref["content_sha256"]:
            raise ArtifactFailure()
        record = research.decode(entry, "evidence")
        source_entry = db.get(AtlasEntry, record["data"]["source_id"])
        if source_entry is None or len(source_entry.content) > 40000:
            raise ArtifactFailure()
        source = research.decode(source_entry, "source")
        if source["case_id"] != record["case_id"]:
            raise ArtifactFailure()
        research.case(db, record["case_id"])
        # Existing original-source parser remains the only quote verifier; bound
        # cached files before entering it (no retrieval or arbitrary file reads).
        from app.services import scientific_sources as sources
        item = db.get(LibraryItem, source["data"]["library_id"])
        if item is None:
            raise ArtifactFailure()
        _bounded(item.metadata_json)
        if (item.source != "scientific_research"
                or source["data"] != {"library_id": item.id, **item.metadata_json}
                or item.file_path != str(sources.artifact_path(source["data"]["identifier"], "pdf"))):
            raise ArtifactFailure()
        for suffix, limit in (("pdf", sources.MAX_BYTES), ("html", 512 * 1024)):
            path = sources.artifact_path(source["data"]["identifier"], suffix)
            if _linked(path) or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > limit:
                raise ArtifactFailure()
        pages = research._source(db, [source], source["id"])
        research._check_quote(record["data"], pages)
        data = source["data"]
        citations.append({**ref, "source_id": source["id"],
            "source_content_sha256": _sha(source_entry.content.encode()),
            "library_id": data["library_id"], "identifier": data["identifier"],
            "title": data["title"], "url": data["url"], "pdf_sha256": data["pdf_sha256"],
            "page": record["data"]["page"], "quote": record["data"]["quote"],
            "validation": "local_original_quote_match_not_claim_verification"})
    check_execution_deadline()
    return citations


def _bundle(db, request, expected_revision, revisions):
    if type(request) is not dict or set(request) != {"artifact_json", "format"} or request["format"] not in ("json", "md", "csv"):
        raise ArtifactFailure()
    _permissions(db)
    result = preview({"artifact_json": request["artifact_json"]}, expected_revision=expected_revision, revisions=revisions)
    citations = _citations(db, _parse(result["artifact_json"])["citations"])
    core = {"preview": result, "citations": citations, "format": request["format"]}
    bundle = {**core, "export_sha256": _sha(arithmetic.canonical(core))}
    if request["format"] == "json":
        raw = arithmetic.canonical(bundle)
    elif request["format"] == "md":
        text = result["preview"]["markdown"] + "\nLocal original-source quote matches (claims unverified):\n"
        for c in citations:
            text += "- " + reports._markdown(f"{c['identifier']} p.{c['page']}: {c['title']} — {c['quote']}") + "\n"
        text += f"\nExport provenance: {bundle['export_sha256']}\n"
        raw = text.encode()
    else:
        raw = result["preview"]["csv"].encode()
    if len(raw) > MAX_OUTPUT or len(arithmetic.canonical(bundle)) > MAX_OUTPUT:
        raise ArtifactFailure()
    return bundle, raw


def _linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400) or info.st_nlink > 1


def _path(key, fmt, *, create=False):
    root = Path(get_settings().attachments_dir).absolute()
    # Reject configured symlinks/junctions too, rather than resolving and trusting
    # a redirected root. Local administrators can still race these checks.
    for parent in [root, *root.parents]:
        if parent.exists() and (parent.is_symlink() or bool(getattr(parent.lstat(), "st_file_attributes", 0) & 0x400)):
            raise ArtifactFailure()
    folder = root / "structured"
    if folder.is_symlink() or (folder.exists() and bool(getattr(folder.lstat(), "st_file_attributes", 0) & 0x400)):
        raise ArtifactFailure()
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{key}.{fmt}"
    if path.resolve().parent != folder.resolve():
        raise ArtifactFailure()
    if path.exists() and (_linked(path) or not stat.S_ISREG(path.stat().st_mode)):
        raise ArtifactFailure()
    return path


def _read(path):
    if path.stat().st_size > MAX_OUTPUT:
        raise ArtifactFailure()
    with path.open("rb") as handle:
        raw = handle.read(MAX_OUTPUT + 1)
    if len(raw) > MAX_OUTPUT:
        raise ArtifactFailure()
    return raw


def _export(db, request, *, expected_revision, revisions):
    bundle, raw = _bundle(db, request, expected_revision, revisions)
    key = bundle["export_sha256"]
    path = _path(key, request["format"], create=True)
    item_id = "artifact-" + key
    metadata = {"bundle": bundle, "bytes_sha256": _sha(raw)}
    check_execution_deadline()
    _permissions(db)
    try:
        with path.open("xb") as handle:
            handle.write(raw)
            handle.flush()
    except FileExistsError:
        if _read(_path(key, request["format"])) != raw:
            raise ArtifactFailure() from None
    check_execution_deadline()
    _permissions(db)
    item = db.get(LibraryItem, item_id)
    if item is None:
        try:
            item = library.register_item(db, item_id=item_id,
                title=_parse(bundle["preview"]["artifact_json"])["report"]["title"],
                file_path=str(path), file_type="document", source=SOURCE,
                metadata=metadata, description="Editable local artifact; supplied claims unverified.")
        except IntegrityError:
            db.rollback()
            item = db.get(LibraryItem, item_id)
    if item is None or item.source != SOURCE or item.file_path != str(path) or item.metadata_json != metadata:
        raise ArtifactFailure()
    return {"library_id": item_id, "export_sha256": key, "bytes_sha256": _sha(raw), "format": request["format"]}


def export(db, request, *, expected_revision, revisions):
    try:
        return _export(db, request, expected_revision=expected_revision, revisions=revisions)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise ArtifactFailure() from None


def download_path(item):
    """Library download boundary: bounded bytes/identity/path verification, no parser."""
    try:
        metadata = item.metadata_json
        _bounded(metadata)
        bundle = metadata["bundle"]
        key = bundle["export_sha256"]
        if (type(key) is not str or not _HEX.fullmatch(key) or bundle["format"] not in ("json", "md", "csv")
                or _sha(arithmetic.canonical({k: v for k, v in bundle.items() if k != "export_sha256"})) != key
                or item.source != SOURCE or item.id != "artifact-" + key):
            raise ArtifactFailure()
        path = _path(key, bundle["format"])
        if item.file_path != str(path) or _sha(_read(path)) != metadata["bytes_sha256"]:
            raise ArtifactFailure()
        return path
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise ArtifactFailure() from None


def verify_export(db, request, output, *, expected_revision, revisions):
    try:
        bundle, raw = _bundle(db, request, expected_revision, revisions)
        expected = {"library_id": "artifact-" + bundle["export_sha256"],
                    "export_sha256": bundle["export_sha256"], "bytes_sha256": _sha(raw), "format": request["format"]}
        item = db.get(LibraryItem, expected["library_id"])
        return (type(output) is dict and output == expected and item is not None
                and item.metadata_json == {"bundle": bundle, "bytes_sha256": _sha(raw)}
                and _read(download_path(item)) == raw)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False
