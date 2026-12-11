"""Synthetic report contracts and real permissioned Task13 host integration."""

import builtins
import copy
import csv
import hashlib
import io
import json
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from app import schemas
from app.models import Plan, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import execution_scope, model_dispatch
from app.services import calculation_receipts, permission_center, plan_engine
from app.services import report_preview as preview
from app.services import skill_execution as execution
from app.services import tool_registry as registry

REPORT = {"title": "Synthetic report", "narrative": "Owner supplied, unverified.",
          "columns": ["Item", "Value"], "rows": [["Synthetic", "0.300000"]]}


def request(report=None):
    return {"report_json": json.dumps(REPORT if report is None else report, ensure_ascii=True)}


def render(req=None):
    return preview.preview(request() if req is None else req,
                           expected_revision=registry._REPORT_REVISION,
                           calculation_revision=registry._DECIMAL_REVISION)


def rehash(output):
    for fmt in ("markdown", "csv"):
        output[fmt + "_sha256"] = hashlib.sha256(output[fmt].encode()).hexdigest()
    core = {k: v for k, v in output.items() if k != "receipt_sha256"}
    output["receipt_sha256"] = hashlib.sha256(calculation_receipts.canonical(core)).hexdigest()
    return output


def prepare(db, *, attempts=1, budget=1):
    skill = SkillPattern(name="Synthetic report skill")
    db.add(skill)
    db.commit()
    execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="preview", tool="report_preview",
                             inputs={"report_json": {"$param": "report_json"}}, max_attempts=attempts)]))
    plan = execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-report", parameters=request(), max_tool_calls=budget,
        deadline_seconds=300))
    plan_engine.approve_plan(db, plan.id)
    return plan


def test_deterministic_exact_receipt_and_csv_round_trip():
    req = request()
    before = copy.deepcopy(req)
    output = render(req)
    assert output == render(req) and req == before
    assert registry._REPORT_REVISION == preview.source_fingerprint(registry._DECIMAL_REVISION)
    assert list(csv.reader(io.StringIO(output["csv"]))) == [REPORT["columns"], *REPORT["rows"]]
    assert "| --- | --- |\n" in output["markdown"]
    assert output["provenance"] == {"text": "supplied_unverified", "citations": "unsupported",
                                    "calculations": [], "csv_escaped_cells": []}
    assert registry.output_verified(registry.TOOLS["report_preview"], req, output)
    assert rehash(copy.deepcopy(output)) == output
    assert render({"report_json": json.dumps(REPORT, indent=2)})["input_sha256"] != output["input_sha256"]


@pytest.mark.parametrize("value", ["=1+1", " +SUM(1)", "-2", "@SUM(1)", "\ttext", "\n=2", "\u00a0=2"])
def test_formula_neutralisation_headers_and_cells(value):
    report = {**REPORT, "columns": [value], "rows": [[value]]}
    output = render(request(report))
    assert list(csv.reader(io.StringIO(output["csv"]))) == [["'" + value], ["'" + value]]
    assert output["provenance"]["csv_escaped_cells"] == [{"row": -1, "column": 0}, {"row": 0, "column": 0}]


def test_markdown_html_links_tables_and_multiline_are_inert():
    value = '<script>alert(1)</script> ![x](https://invalid.example/x) | \\ **bold**\n# heading\t'
    report = {**REPORT, "title": value[:120], "narrative": value, "columns": ["x"], "rows": [[value]]}
    output = render(request(report))
    md = output["markdown"]
    assert "`<script>alert(1)</script> ![x](https://invalid.example/x) " in md
    assert "&#124;" in md and "&#10;" in md and "&#9;" in md
    assert "\n# heading" not in md
    assert list(csv.reader(io.StringIO(output["csv"]))) == [["x"], [value]]


def test_bare_urls_and_email_cannot_form_gfm_autolinks():
    value = "https://example/ http://example/ www.example.com person@example.com <https://example/>"
    report = {**REPORT, "title": value, "narrative": value,
              "columns": ["https://example/"], "rows": [[value]]}
    output = render(request(report))
    md = output["markdown"]
    # Entire user values are literal code spans; GFM cannot autolink code nodes.
    assert "`" + value + "`" in md
    assert list(csv.reader(io.StringIO(output["csv"]))) == [["https://example/"], [value]]


@pytest.mark.parametrize("field,value", [
    ("title", ""), ("title", "x" * 121), ("narrative", "x" * 2001),
    ("columns", []), ("columns", ["x"] * 9), ("columns", ["x", "x"]),
    ("columns", ["x" * 81]), ("rows", [["x"]]), ("rows", [["a", "b"]] * 51),
    ("rows", [[True, "b"]]), ("rows", [[3, "b"]]), ("rows", [["x" * 257, "b"]]),
    ("rows", [[{"path": "synthetic.txt"}, "b"]]),
    ("citations", ["unverified-source"]), ("source_id", "not-authorised"), ("export_path", "synthetic.md"),
])
def test_invalid_shapes_bounds_and_unsupported_sources_fail_closed(field, value):
    with pytest.raises(preview.PreviewFailure, match="Invalid report preview input"):
        render(request({**REPORT, field: value}))


@pytest.mark.parametrize("value", ["\r", "\x00", "\x1b", "\ufeff", "\u202e", "\u200b", "\ud800"])
def test_unicode_controls_and_surrogates_rejected(value):
    with pytest.raises(preview.PreviewFailure):
        render(request({**REPORT, "narrative": value}))


@pytest.mark.parametrize("req", [None, {}, {"report_json": 1}, {"report_json": "{}", "extra": "x"},
    {"report_json": '{"title":"a","title":"b"}'}, {"report_json": "[" * 1100 + "]" * 1100},
    {"report_json": "x" * 32769}, {"report_json": "é" * 17000}, {"report_json": "\ud800"}])
def test_raw_input_bounds_duplicates_and_deep_json(req):
    with pytest.raises(preview.PreviewFailure):
        preview.preview(req, expected_revision=registry._REPORT_REVISION,
                        calculation_revision=registry._DECIMAL_REVISION)


def test_verified_numeric_cells_and_rehashed_arithmetic_forgery():
    numeric = calculation_receipts.calculate({"operation": "subtract", "left": "1", "right": "2"},
                                             expected_revision=registry._DECIMAL_REVISION)
    report = {**REPORT, "columns": ["Verified"], "rows": [[{"calculation": numeric}]]}
    output = render(request(report))
    assert list(csv.reader(io.StringIO(output["csv"]))) == [["Verified"], ["-1.000000"]]
    assert output["provenance"]["calculations"][0]["receipt_sha256"] == numeric["receipt_sha256"]
    assert output["provenance"]["csv_escaped_cells"] == []
    report["rows"] *= 9
    with pytest.raises(preview.PreviewFailure):
        render(request(report))
    numeric["result"] = "2.000000"
    core = {k: v for k, v in numeric.items() if k != "receipt_sha256"}
    numeric["receipt_sha256"] = hashlib.sha256(calculation_receipts.canonical(core)).hexdigest()
    report["rows"] = [[{"calculation": numeric}]]
    with pytest.raises(preview.PreviewFailure, match="not verified"):
        render(request(report))


def test_output_limit_is_rejected_not_truncated():
    # Valid <=32KiB input expands to >64KiB escaped Markdown.
    report = {**REPORT, "columns": ["x"], "rows": [["|" * 256] for _ in range(50)]}
    with pytest.raises(preview.PreviewFailure, match="output exceeds"):
        render(request(report))


@pytest.mark.parametrize("text,expected", [("`", "`` ` ``"), ("``x`", "``` ``x` ```"),
    (" a ", "`  a  `"), ("  ", "`  `"), ("a|b", "`a`&#124;`b`"), ("", "")])
def test_literal_spans_preserve_delimiter_and_whitespace_boundaries(text, expected):
    assert preview._markdown(text) == expected


@pytest.mark.parametrize("field,value", [("markdown", "forged"), ("csv", "forged"),
    ("provenance", {"text": "verified"}), ("implementation_revision", "f" * 64), ("extra", True)])
def test_rehashed_output_forgery_rejected(field, value):
    output = render()
    output[field] = value
    rehash(output)
    assert not registry.output_verified(registry.TOOLS["report_preview"], request(), output)


def test_source_change_fails_closed(monkeypatch):
    monkeypatch.setattr(preview, "source_fingerprint", lambda revision: "f" * 64)
    with pytest.raises(preview.PreviewFailure, match="revision mismatch"):
        render()


def test_pure_render_has_no_io_or_model_and_is_concurrent(monkeypatch):
    req, expected = request(), render()

    def forbidden(*args, **kwargs):
        pytest.fail("Pure render attempted an effect")

    # Host-only source provenance reads happen before this pure rendering boundary.
    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(io, "open", forbidden)
        patch.setattr(socket, "socket", forbidden)
        patch.setattr(subprocess, "Popen", forbidden)
        actual = preview._render(req, registry._REPORT_REVISION, registry._DECIMAL_REVISION)
    assert actual == expected
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: render(req), range(32))) == [expected] * 32


@pytest.mark.parametrize("boundary", ["handler", "output_verifier"])
def test_registry_denies_physical_model_dispatch_and_preserves_parent(db_session, monkeypatch, boundary):
    calls = []

    def forbidden(*args):
        with model_dispatch("ollama", "synthetic-denied"):
            calls.append(True)
        return {}

    spec = registry.TOOLS["report_preview"]
    monkeypatch.setitem(registry.TOOLS, "report_preview", replace(spec, **{boundary: forbidden}))
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "report_preview", request(), confirm=True)
        assert run.status == "failed" and run.output_json is None
        assert parent.max_calls == 3 and parent.attempts == [] and calls == []


def test_permission_disabled_and_malformed_input(db_session):
    assert registry.run_tool(db_session, "report_preview", request()).status == "blocked"
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert registry.run_tool(db_session, "report_preview", request(), confirm=True).status == "blocked"
    permission_center.set_permission_level(db_session, "code_execution", "allowed")
    definition = db_session.query(ToolDefinition).filter_by(tool_name="report_preview").one()
    definition.enabled = False
    db_session.commit()
    assert registry.run_tool(db_session, "report_preview", request(), confirm=True).status == "blocked"
    definition.enabled = True
    db_session.commit()
    run = registry.run_tool(db_session, "report_preview", {"report_json": "SYNTHETIC_INVALID"}, confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert "SYNTHETIC_INVALID" not in run.error_summary


@pytest.mark.parametrize("mode", ["tamper", "revoked", "cancelled", "recover"])
def test_durable_receipt_recovery_and_fresh_authority(db_session, mode):
    plan = prepare(db_session)
    result = execution.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "completed"
    run = db_session.query(ToolRun).one()
    assert run.verified_output_hash == execution.digest(run.output_json)
    if mode == "tamper":
        run.output_json = rehash({**run.output_json, "csv": "forged"})
        run.verified_output_hash = execution.digest(run.output_json)
    elif mode == "revoked":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
    elif mode == "cancelled":
        plan.status = "cancelled"
    else:
        plan.steps[0].status, plan.status = "in_progress", "active"
    db_session.commit()
    if mode == "cancelled":
        with pytest.raises(ValueError, match="approved executable plan required"):
            execution.resume(db_session, plan.id, confirm=True)
        assert db_session.get(Plan, plan.id).status == "cancelled"
        assert db_session.query(ToolRun).count() == 1
        return
    result = execution.resume(db_session, plan.id, confirm=True)
    if mode == "recover":
        assert result["status"] == "completed" and result["steps"][0]["reserved_attempts"] == 1
    else:
        assert result["status"] != "completed"
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("recovered", [False, True])
def test_original_deadline_rechecked_after_report_verification(db_session, monkeypatch, recovered):
    spec = registry.TOOLS["report_preview"]
    late_enabled = []

    def late(request, output):
        verified = spec.output_verifier(request, output)
        if late_enabled:
            monkeypatch.setattr(time, "time", lambda: plan.execution_json["deadline"] + 1)
        return verified

    monkeypatch.setitem(registry.TOOLS, "report_preview", replace(spec, output_verifier=late))
    plan = prepare(db_session)
    if recovered:
        assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        plan.steps[0].status, plan.status = "in_progress", "active"
        db_session.commit()
    late_enabled.append(True)
    result = execution.resume(db_session, plan.id, confirm=True)
    assert result["status"] != "completed"
    run = db_session.query(ToolRun).one()
    assert run.status == ("completed" if recovered else "failed")
    assert db_session.get(Plan, plan.id).status != "completed"


def test_maximum_table_and_empty_data_rows():
    report = {**REPORT, "columns": [str(i) for i in range(8)], "rows": [["x"] * 8 for _ in range(50)]}
    assert len(list(csv.reader(io.StringIO(render(request(report))["csv"])))) == 51
    report["rows"] = []
    assert list(csv.reader(io.StringIO(render(request(report))["csv"]))) == [report["columns"]]


def test_forged_handler_and_expired_parent_never_complete(db_session, monkeypatch):
    spec = registry.TOOLS["report_preview"]
    forged = rehash({**render(), "markdown": "forged"})
    monkeypatch.setitem(registry.TOOLS, "report_preview", replace(spec, handler=lambda *a: forged))
    run = registry.run_tool(db_session, "report_preview", request(), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    with execution_scope(latency_ms=0):
        run = registry.run_tool(db_session, "report_preview", request(), confirm=True)
    assert run.status == "failed" and run.output_json is None
