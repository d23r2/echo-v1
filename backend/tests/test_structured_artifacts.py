"""Synthetic editable documents, original-source citations and real host boundaries."""

import copy
import hashlib
import json
import os
import socket
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import schemas
from app.config import get_settings
from app.db import get_db
from app.main import app
from app.models import AtlasEntry, LibraryItem, SkillPattern, ToolRun
from app.providers.base import current_execution, execution_scope, model_dispatch
from app.services import permission_center, plan_engine
from app.services import scientific_research as research
from app.services import scientific_sources as sources
from app.services import skill_execution as execution
from app.services import structured_artifacts as artifacts
from app.services import tool_registry as registry
from tests.test_scientific_sources import IDENT, QUOTE, citation_bytes, paper_bytes


def document():
    return {
        "report": {
            "title": "Synthetic editable report",
            "narrative": "Supplied assumptions.",
            "columns": ["Label", "Value"],
            "rows": [["total", {"math_index": 0}]],
        },
        "mathematics": {"operation": "dot", "left_json": '["2","3"]', "right_json": '["4","5"]'},
        "citations": [],
    }


def request(doc=None, fmt=None):
    value = {"artifact_json": json.dumps(doc if doc is not None else document())}
    return {**value, "format": fmt} if fmt else value


def preview(req=None):
    return artifacts.preview(
        req or request(),
        expected_revision=registry._ARTIFACT_REVISION,
        revisions=registry._artifact_dependencies(),
    )


def export(db, req):
    return artifacts.export(
        db, req, expected_revision=registry._ARTIFACT_REVISION, revisions=registry._artifact_dependencies()
    )


def verified(db, req, output):
    return artifacts.verify_export(
        db,
        req,
        output,
        expected_revision=registry._ARTIFACT_REVISION,
        revisions=registry._artifact_dependencies(),
    )


@pytest.fixture
def storage(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path / "attachments"))
    return tmp_path / "attachments"


def test_preview_editing_proofs_and_determinism():
    req = request()
    before = copy.deepcopy(req)
    out = preview(req)
    assert req == before and out == preview(req)
    assert "23.000000" in out["preview"]["markdown"]
    assert out["math_cells"] == [{"row": 0, "column": 1, "index": 0}]
    assert out["claims"] == "supplied_unverified" and out["citations"].startswith("pending_")
    assert artifacts.verify(
        req, out, expected_revision=registry._ARTIFACT_REVISION, revisions=registry._artifact_dependencies()
    )
    doc = json.loads(out["artifact_json"])
    doc["report"]["narrative"] = "Edited locally."
    assert preview(request(doc))["receipt_sha256"] != out["receipt_sha256"]


@pytest.mark.parametrize(
    "op,left,right,expected",
    [
        ("mean", '["1","2"]', "null", "1.500000"),
        ("polynomial", '["2","3"]', '"4"', "11.000000"),
        ("matvec", '[["1","2"],["3","4"]]', '["2","3"]', "18.000000"),
        ("divide", '"1"', '"3"', "0.333333"),
    ],
)
def test_reuse_generic_math(op, left, right, expected):
    doc = document()
    doc["mathematics"] = {"operation": op, "left_json": left, "right_json": right}
    if op == "matvec":
        doc["report"]["rows"][0][1] = {"math_index": 1}
    assert expected in preview(request(doc))["preview"]["csv"]


@pytest.mark.parametrize(
    "change",
    [
        "extra",
        "rows",
        "columns",
        "index",
        "boolean",
        "unused",
        "type",
        "duplicate_cite",
        "hash",
        "cite_count",
    ],
)
def test_schema_denials(change):
    doc = document()
    if change == "extra":
        doc["path"] = "../outside"
    elif change == "rows":
        doc["report"]["rows"] *= 11
    elif change == "columns":
        doc["report"]["columns"] = [str(i) for i in range(9)]
    elif change == "index":
        doc["report"]["rows"][0][1] = {"math_index": 9}
    elif change == "boolean":
        doc["report"]["rows"][0][1] = {"math_index": True}
    elif change == "unused":
        doc["report"]["rows"] = []
    elif change == "type":
        doc["report"]["rows"] = ["invalid"]
    elif change == "duplicate_cite":
        doc["citations"] = [{"evidence_id": "synthetic", "content_sha256": "0" * 64}] * 2
    elif change == "hash":
        doc["citations"] = [{"evidence_id": "synthetic", "content_sha256": "A" * 64}]
    else:
        doc["citations"] = [{"evidence_id": str(i), "content_sha256": "0" * 64} for i in range(5)]
    with pytest.raises(ValueError):
        preview(request(doc))


@pytest.mark.parametrize("raw", ['{"report":{},"report":{}}', '{"a":NaN}', "[" * 1001, "x" * 4001, "\ud800"])
def test_raw_bounded_parser(raw):
    with pytest.raises(ValueError):
        preview({"artifact_json": raw})


@pytest.mark.parametrize(
    "payload",
    [
        "=1+2",
        " @SUM(1)",
        "\t=2",
        "<script>alert(1)</script>",
        "[x](https://example.invalid)",
        "|`\nwww.example.invalid",
    ],
)
def test_reuse_injection_guards(payload):
    doc = document()
    doc["report"]["rows"][0][0] = payload
    out = preview(request(doc))
    assert payload not in out["preview"]["markdown"] or payload in (
        "=1+2",
        " @SUM(1)",
        "<script>alert(1)</script>",
        "[x](https://example.invalid)",
    )
    if payload.lstrip().startswith(("=", "@")):
        assert "'" + payload in out["preview"]["csv"]
    assert out["preview"]["provenance"]["text"] == "supplied_unverified"


@pytest.mark.parametrize(
    "field", ["artifact_json", "mathematics", "preview", "math_cells", "implementation_revision"]
)
def test_rehashed_preview_tampering(field):
    req = request()
    out = preview(req)
    out[field] = "forged"
    out["receipt_sha256"] = artifacts._sha(
        artifacts.arithmetic.canonical({k: v for k, v in out.items() if k != "receipt_sha256"})
    )
    assert not artifacts.verify(
        req, out, expected_revision=registry._ARTIFACT_REVISION, revisions=registry._artifact_dependencies()
    )


def test_untrusted_revision_and_output_bounds():
    with pytest.raises(ValueError):
        artifacts.preview(request(), expected_revision="0" * 64, revisions=registry._artifact_dependencies())
    value = {"x": "x" * (artifacts.MAX_OUTPUT + 1)}
    assert not artifacts.verify(
        request(),
        value,
        expected_revision=registry._ARTIFACT_REVISION,
        revisions=registry._artifact_dependencies(),
    )


@pytest.mark.parametrize("fmt", ["json", "md", "csv"])
def test_library_roundtrip_and_idempotency(db_session, storage, monkeypatch, fmt):
    req = request(fmt=fmt)
    out = export(db_session, req)
    assert verified(db_session, req, out)
    assert export(db_session, req) == out and db_session.query(LibraryItem).count() == 1
    item = db_session.get(LibraryItem, out["library_id"])
    path = artifacts.download_path(item)
    assert path.parent == storage / "structured" and path.name.endswith("." + fmt)
    assert out["bytes_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    if fmt == "json":
        assert json.loads(path.read_bytes())["preview"]["artifact_json"] == preview()["artifact_json"]
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db_session)
    response = TestClient(app).get(f"/api/library/{item.id}/download")
    assert response.status_code == 200 and response.content == path.read_bytes()
    assert response.headers["content-type"] == "application/octet-stream"
    path.write_bytes(b"tampered")
    assert TestClient(app).get(f"/api/library/{item.id}/download").status_code == 404
    assert not verified(db_session, req, out)


@pytest.mark.parametrize("fmt", ["../outside", "html", "pdf", "../../private", "JSON"])
def test_no_arbitrary_export_format_path(db_session, storage, fmt):
    with pytest.raises(ValueError):
        export(db_session, request(fmt=fmt))
    assert not storage.exists() and db_session.query(LibraryItem).count() == 0


def test_edit_creates_new_export_never_overwrites(db_session, storage):
    a = export(db_session, request(fmt="json"))
    old = artifacts.download_path(db_session.get(LibraryItem, a["library_id"])).read_bytes()
    doc = document()
    doc["report"]["title"] = "Edited"
    b = export(db_session, request(doc, "json"))
    assert a["library_id"] != b["library_id"] and db_session.query(LibraryItem).count() == 2
    assert artifacts.download_path(db_session.get(LibraryItem, a["library_id"])).read_bytes() == old


@pytest.mark.parametrize("fault", ["row_commit", "partial", "metadata", "wrong_output"])
def test_recovery_and_conflicts(db_session, storage, monkeypatch, fault):
    req = request(fmt="json")
    if fault in ("row_commit", "partial"):

        def interrupted(*a, **kw):
            raise RuntimeError("synthetic interruption")

        with monkeypatch.context() as patch:
            patch.setattr(artifacts.library, "register_item", interrupted)
            with pytest.raises(RuntimeError):
                export(db_session, req)
        assert db_session.query(LibraryItem).count() == 0
        path = next((storage / "structured").iterdir())
        if fault == "partial":
            path.write_bytes(b"partial")
            with pytest.raises(ValueError):
                export(db_session, req)
            assert path.read_bytes() == b"partial"
        else:
            out = export(db_session, req)
            assert verified(db_session, req, out) and db_session.query(LibraryItem).count() == 1
    else:
        out = export(db_session, req)
        if fault == "metadata":
            item = db_session.get(LibraryItem, out["library_id"])
            item.metadata_json = {}
            db_session.commit()
        else:
            out["bytes_sha256"] = "0" * 64
        assert not verified(db_session, req, out)


@pytest.mark.parametrize("key", ["file_read", "file_write"])
def test_export_permissions_refreshed(db_session, storage, key):
    req = request(fmt="json")
    out = export(db_session, req)
    permission_center.set_permission_level(db_session, key, "disabled")
    with pytest.raises(ValueError):
        export(db_session, req)
    assert not verified(db_session, req, out)


def test_confirmation_deadline_and_model_accounting(db_session, storage):
    assert registry.run_tool(db_session, "artifact_export", request(fmt="json")).status == "blocked"
    assert not storage.exists()
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "artifact_preview", request(), confirm=True)
        assert run.status == "completed" and current_execution() is parent
        assert parent.max_calls == 3 and not parent.attempts
    with execution_scope(max_calls=3, latency_ms=0, db=db_session):
        run = registry.run_tool(db_session, "artifact_export", request(fmt="json"), confirm=True)
        assert run.status == "failed"
    assert not storage.exists()


def test_no_preview_transport_or_mutation(db_session, storage, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("forbidden effect")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    original = Path.open

    def no_write(self, mode="r", *a, **k):
        assert not any(x in mode for x in ("w", "a", "x", "+"))
        return original(self, mode, *a, **k)

    monkeypatch.setattr(Path, "open", no_write)
    assert preview()["mathematics"]["scalar_result"] == "23.000000"
    assert not storage.exists()


@pytest.mark.parametrize("which", ["handler", "verifier"])
def test_model_dispatch_denied(db_session, monkeypatch, which):
    hit = []

    def forbidden(*a, **k):
        with model_dispatch("ollama", "synthetic-forbidden"):
            hit.append(True)

    monkeypatch.setattr(artifacts.mathematics, "calculate" if which == "handler" else "verify", forbidden)
    run = registry.run_tool(db_session, "artifact_preview", request(), confirm=True)
    assert run.status == "failed" and not hit


@pytest.fixture
def citation(db_session, storage, monkeypatch):
    monkeypatch.setattr(get_settings(), "scientific_research_enabled", True)
    monkeypatch.setattr(
        sources, "download", lambda i, kind: citation_bytes() if kind == "abs" else paper_bytes()
    )
    root = research.create_case(
        db_session,
        schemas.ResearchCaseCreate(
            operation_key="synthetic-case",
            confirmed=True,
            claim="Synthetic bounded claim",
            author="fixture",
            scope="No real empirical claim",
        ),
    )
    source = research.add_source(
        db_session,
        root["id"],
        schemas.ResearchSourceCreate(operation_key="paper", confirmed=True, identifier=IDENT),
    )
    record = research.add_evidence(
        db_session,
        root["id"],
        schemas.ResearchEvidenceCreate(
            operation_key="quote",
            confirmed=True,
            source_id=source["id"],
            page=1,
            quote=QUOTE,
            observation="Synthetic observation",
            relation="supports",
            limitations="Synthetic only",
        ),
    )
    entry = db_session.get(AtlasEntry, record["id"])
    return {"evidence_id": entry.id, "content_sha256": hashlib.sha256(entry.content.encode()).hexdigest()}


def test_original_citation_provenance_no_retrieval(db_session, storage, citation, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("no source retrieval")

    monkeypatch.setattr(sources, "download", forbidden)
    before = {e.id: e.content for e in db_session.query(AtlasEntry).all()}
    doc = document()
    doc["citations"] = [citation]
    req = request(doc, "json")
    out = export(db_session, req)
    assert verified(db_session, req, out)
    bundle = json.loads(artifacts.download_path(db_session.get(LibraryItem, out["library_id"])).read_bytes())
    assert bundle["citations"][0]["quote"] == QUOTE
    assert bundle["citations"][0]["validation"] == "local_original_quote_match_not_claim_verification"
    assert {e.id: e.content for e in db_session.query(AtlasEntry).all()} == before


@pytest.mark.parametrize(
    "fault", ["missing", "hash", "inactive", "quote", "pdf", "source", "research_disabled"]
)
def test_citation_denials(db_session, storage, citation, monkeypatch, fault):
    doc = document()
    doc["citations"] = [citation]
    entry = db_session.get(AtlasEntry, citation["evidence_id"])
    if fault == "missing":
        doc["citations"][0]["evidence_id"] = "missing"
    elif fault == "hash":
        doc["citations"][0]["content_sha256"] = "0" * 64
    elif fault == "inactive":
        entry.status = "archived"
        db_session.commit()
    elif fault == "quote":
        data = json.loads(entry.content)
        data["data"]["quote"] = "Missing fabricated original quote"
        entry.content = research.canonical(data)
        db_session.commit()
        doc["citations"][0]["content_sha256"] = hashlib.sha256(entry.content.encode()).hexdigest()
    elif fault == "pdf":
        sources.artifact_path(IDENT, "pdf").write_bytes(b"tampered")
    elif fault == "source":
        data = json.loads(entry.content)
        src = db_session.get(AtlasEntry, data["data"]["source_id"])
        src.status = "archived"
        db_session.commit()
    else:
        monkeypatch.setattr(get_settings(), "scientific_research_enabled", False)
    with pytest.raises(ValueError):
        export(db_session, request(doc, "json"))
    assert db_session.query(LibraryItem).filter_by(source=artifacts.SOURCE).count() == 0


def test_pure_composition_and_recovery(db_session):
    skill = SkillPattern(name="Synthetic artifact composition")
    db_session.add(skill)
    db_session.commit()
    execution.configure(
        db_session,
        skill.id,
        schemas.SkillExecutableSpec(
            version=1,
            steps=[
                schemas.SkillStepSpec(key="draft", tool="artifact_preview", inputs=request()),
                schemas.SkillStepSpec(
                    key="validated",
                    tool="artifact_preview",
                    depends_on=["draft"],
                    inputs={"artifact_json": {"$step": "draft", "output": "artifact_json"}},
                ),
            ],
        ),
    )
    plan = execution.create_run(
        db_session, skill.id, schemas.SkillRunRequest(idempotency_key="synthetic-artifact", max_tool_calls=2)
    )
    plan_engine.approve_plan(db_session, plan.id)
    result = execution.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "completed" and len(result["steps"]) == 2
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 2
    assert not registry.TOOLS["artifact_export"].replay_safe
    assert not execution._composable(registry.TOOLS["artifact_export"])


def test_hardlinked_file_rejected(db_session, storage, tmp_path):
    out = export(db_session, request(fmt="json"))
    item = db_session.get(LibraryItem, out["library_id"])
    path = artifacts.download_path(item)
    os.link(path, tmp_path / "linked.json")
    with pytest.raises(ValueError):
        artifacts.download_path(item)
    with pytest.raises(ValueError):
        export(db_session, request(fmt="json"))


def test_redirected_storage_rejected(db_session, storage, monkeypatch):
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == storage / "structured" or original(path))
    with pytest.raises(ValueError):
        export(db_session, request(fmt="json"))
    assert db_session.query(LibraryItem).count() == 0


def test_oversized_file_and_missing_file_rejected(db_session, storage):
    req = request(fmt="json")
    out = export(db_session, req)
    item = db_session.get(LibraryItem, out["library_id"])
    path = artifacts.download_path(item)
    path.write_bytes(b"x" * (artifacts.MAX_OUTPUT + 1))
    assert not verified(db_session, req, out)
    path.unlink()
    with pytest.raises(ValueError):
        artifacts.download_path(item)


def test_explicit_recovery_in_new_session(db_session, storage):
    req = request(fmt="json")
    out = export(db_session, req)
    with Session(db_session.get_bind()) as recovered:
        assert verified(recovered, req, out)
        assert export(recovered, req) == out
        assert recovered.query(LibraryItem).count() == 1


def test_post_write_deadline_leaves_exact_recoverable_orphan(db_session, storage, monkeypatch):
    req = request(fmt="json")
    original = artifacts._permissions
    calls = []
    with execution_scope(max_calls=3, db=db_session) as state:

        def expire_after_write(db):
            original(db)
            calls.append(True)
            if len(calls) == 3:
                state.deadline = 0
                artifacts.check_execution_deadline()

        with monkeypatch.context() as patch:
            patch.setattr(artifacts, "_permissions", expire_after_write)
            with pytest.raises(Exception, match="latency_budget"):
                export(db_session, req)
    assert db_session.query(LibraryItem).count() == 0
    assert len(list((storage / "structured").iterdir())) == 1
    out = export(db_session, req)
    assert verified(db_session, req, out)


@pytest.mark.parametrize("mode", ["cancelled", "budget", "ambiguous_write"])
def test_real_export_host_recovery_gates(db_session, storage, monkeypatch, mode):
    skill = SkillPattern(name="Synthetic explicit artifact export")
    db_session.add(skill)
    db_session.commit()
    execution.configure(
        db_session,
        skill.id,
        schemas.SkillExecutableSpec(
            version=1,
            steps=[
                schemas.SkillStepSpec(
                    key="export", tool="artifact_export", inputs=request(fmt="json"), max_attempts=2
                )
            ],
        ),
    )
    plan = execution.create_run(
        db_session,
        skill.id,
        schemas.SkillRunRequest(
            idempotency_key="synthetic-artifact-export", max_tool_calls=0 if mode == "budget" else 2
        ),
    )
    plan_engine.approve_plan(db_session, plan.id)
    if mode == "cancelled":
        plan.status = "cancelled"
        db_session.commit()
        with pytest.raises(ValueError, match="approved"):
            execution.resume(db_session, plan.id, confirm=True)
    elif mode == "budget":
        assert execution.resume(db_session, plan.id, confirm=True)["status"] == "blocked"
    else:

        def interrupted(*a, **kw):
            raise RuntimeError("synthetic interruption")

        with monkeypatch.context() as patch:
            patch.setattr(artifacts.library, "register_item", interrupted)
            assert execution.resume(db_session, plan.id, confirm=True)["status"] == "blocked"
        assert (
            execution.resume(db_session, plan.id, confirm=True)["stop_reason"]
            == "ambiguous_side_effect_requires_resolution"
        )
        assert db_session.query(ToolRun).count() == 1
        assert db_session.query(LibraryItem).count() == 0
    if mode != "ambiguous_write":
        assert not storage.exists() and db_session.query(ToolRun).count() == 0


@pytest.mark.parametrize("drift", ["metadata", "path", "source"])
def test_citation_library_drift_rejected_before_parser(db_session, storage, citation, monkeypatch, drift):
    entry = db_session.get(AtlasEntry, citation["evidence_id"])
    source = db_session.get(AtlasEntry, json.loads(entry.content)["data"]["source_id"])
    item = db_session.get(LibraryItem, json.loads(source.content)["data"]["library_id"])
    if drift == "metadata":
        item.metadata_json = {**item.metadata_json, "identifier": "2401.99999v1"}
    elif drift == "path":
        item.file_path = str(storage / "scientific" / "2401.99999v1.pdf")
    else:
        item.source = "different_source"
    db_session.commit()
    calls = []

    def forbidden(*a, **kw):
        calls.append(True)
        raise AssertionError("parser must not receive drifted Library source")

    monkeypatch.setattr(sources, "load", forbidden)
    doc = document()
    doc["citations"] = [citation]
    with pytest.raises(ValueError):
        export(db_session, request(doc, "json"))
    assert not calls and not (storage / "structured").exists()
    assert db_session.query(LibraryItem).filter_by(source=artifacts.SOURCE).count() == 0
