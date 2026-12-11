"""Synthetic scenario/model provenance, document injection and durable host checks."""

import builtins
import copy
import csv
import decimal
import hashlib
import io
import json
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction

import pytest

from app import schemas
from app.models import Plan, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import execution_scope, model_dispatch
from app.services import (
    calculation_receipts,
    engineering_calculation,
    permission_center,
    plan_engine,
    report_preview,
)
from app.services import scenario_report as scenario
from app.services import skill_execution as execution
from app.services import tool_registry as registry

DATA = {"title": "Synthetic DC scenarios", "voltage": "12.5", "currents": ["0.2", "-1", "0.000001"]}
REVISIONS = {"expected_revision": registry._SCENARIO_REVISION,
             "calculation_revision": registry._DECIMAL_REVISION,
             "engineering_revision": registry._ENGINEERING_REVISION,
             "report_revision": registry._REPORT_REVISION}


def request(data=None):
    return {"scenario_json": json.dumps(DATA if data is None else data)}


def render(req=None):
    return scenario.render(request() if req is None else req, **REVISIONS)


def verified(output, req=None):
    return registry.output_verified(registry.TOOLS["dc_sweep_report"], request() if req is None else req, output)


def rehash(output):
    core = {k: v for k, v in output.items() if k != "receipt_sha256"}
    output["receipt_sha256"] = hashlib.sha256(calculation_receipts.canonical(core)).hexdigest()
    return output


def prepare(db, *, budget=1):
    skill = SkillPattern(name="Synthetic scenario skill")
    db.add(skill)
    db.commit()
    execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="sweep", tool="dc_sweep_report",
                             inputs={"scenario_json": {"$param": "scenario_json"}})]))
    plan = execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-scenario", parameters=request(), max_tool_calls=budget,
        deadline_seconds=300))
    plan_engine.approve_plan(db, plan.id)
    return plan


def test_ordered_scenarios_and_safe_editable_report():
    out = render()
    assert verified(out)
    assert [v["quantity"]["value"] for v in out["scenarios"]] == ["2.500000", "-12.500000", "0.000012"]
    assert [(v["inexact"], v["rounded"]) for v in out["scenarios"]] == [(False, False), (False, False), (True, True)]
    assert all(v["quantity"]["unit"] == "W" for v in out["scenarios"])
    report = out["report"]
    rows = list(csv.reader(io.StringIO(report["csv"])))
    assert rows == [["Scenario", "Current (A)", "Power (W)", "Inexact", "Rounded"],
                    ["1", "0.2", "2.500000", "false", "false"],
                    ["2", "'-1", "-12.500000", "false", "false"],
                    ["3", "0.000001", "0.000012", "true", "true"]]
    assert report["provenance"]["csv_escaped_cells"] == [{"row": 1, "column": 1}]
    assert [p["receipt_sha256"] for p in report["provenance"]["calculations"]] == [
        s["arithmetic"]["receipt_sha256"] for s in out["scenarios"]]
    assert "assumptions" in report["markdown"] and "No citations verified" in report["markdown"]
    assert out["policy"]["input_evidence"] == "supplied_unverified"
    assert out["policy"]["design_certification"] is False


def test_maximum_sweep_matches_independent_exact_rational_oracle():
    data = {**DATA, "voltage": "999999999999.999999", "currents": [
        "999999999999.999999", "-999999999999.999999", "0.000001", "0", "-0", "0.100000", "1", "1"]}
    out = render(request(data))
    assert len(out["scenarios"]) == len(out["report"]["provenance"]["calculations"]) == 8
    assert len(calculation_receipts.canonical(out)) <= 32768
    assert verified(out, request(data))
    for current, result in zip(data["currents"], out["scenarios"], strict=True):
        exact = Fraction(data["voltage"]) * Fraction(current)
        scaled = abs(exact) * 1000000
        q, r = divmod(scaled.numerator, scaled.denominator)
        q += 2 * r > scaled.denominator or (2 * r == scaled.denominator and q % 2 == 1)
        expected = ("-" if exact < 0 and q else "") + f"{q // 1000000}.{q % 1000000:06d}"
        assert result["quantity"]["value"] == expected
        assert result["inexact"] is (Fraction(expected) != exact)
    assert out["scenarios"][-1] == out["scenarios"][-2]  # duplicates preserved, not deduplicated


@pytest.mark.parametrize("title", ["[x](https://example.invalid) <script>x</script>",
    "` | www.example.invalid", "=SUM(1,2)", "synthetic@example.invalid", "![x](x)", "@note"])
def test_title_uses_existing_inert_markdown_policy(title):
    req = request({**DATA, "title": title})
    out = render(req)
    assert verified(out, req)
    assert report_preview._markdown(title) in out["report"]["markdown"]
    assert out["report"]["markdown"].count("Verified decimal cells") == 1


@pytest.mark.parametrize("data", [None, [], {}, {**DATA, "extra": "no"},
    {**DATA, "title": ""}, {**DATA, "title": " "}, {**DATA, "title": "x" * 81},
    {**DATA, "title": "\u202eprivate"}, {**DATA, "title": "\ud800"},
    {**DATA, "currents": []}, {**DATA, "currents": ["1"] * 9},
    {**DATA, "currents": "1"}, {**DATA, "currents": [True]}, {**DATA, "currents": [1]},
    {**DATA, "currents": ["1e3"]}, {**DATA, "currents": ["0.0000001"]},
    {**DATA, "voltage": "1000000000000"}, {**DATA, "voltage": "1" * 21},
    {**DATA, "voltage": "NaN"}, {**DATA, "voltage": "1\n"},
    {**DATA, "currents": ["1", "SYNTHETIC_BAD_VALUE"]},
], ids=lambda v: type(v).__name__)
def test_malformed_scenario_fails_atomically_and_safely(data):
    with pytest.raises((scenario.ScenarioFailure, engineering_calculation.EngineeringFailure,
                        report_preview.PreviewFailure, calculation_receipts.candidate.CalculationFailure)) as exc:
        render({"scenario_json": json.dumps(data)})
    assert "SYNTHETIC_BAD_VALUE" not in str(exc.value)


@pytest.mark.parametrize("req", [{}, [], {"scenario_json": 1}, {"scenario_json": "{}", "extra": 1},
    {"scenario_json": '{"title":"x","title":"y","voltage":"1","currents":["1"]}'},
    {"scenario_json": " " * 2049}, {"scenario_json": "é" * 1100},
    {"scenario_json": "[" * 1500}, {"scenario_json": "\ud800"}])
def test_wire_limits_and_duplicate_fields(req):
    with pytest.raises(scenario.ScenarioFailure):
        render(req)


@pytest.mark.parametrize("kind", ["arithmetic", "unit", "order", "missing", "extra", "flags",
    "csv", "markdown", "provenance", "request", "policy", "dependencies", "revision"])
def test_fully_rehashed_nested_forgery_denied(kind):
    out = render()
    if kind == "arithmetic":
        out["scenarios"][0]["arithmetic"]["result"] = "999.000000"
        rehash(out["scenarios"][0]["arithmetic"])
        out["scenarios"][0]["quantity"]["value"] = "999.000000"
    elif kind == "unit":
        out["scenarios"][0]["quantity"]["unit"] = "kW"
    elif kind == "order":
        out["scenarios"].reverse()
    elif kind == "missing":
        out["scenarios"].pop()
    elif kind == "extra":
        out["scenarios"].append(out["scenarios"][0])
    elif kind == "flags":
        out["scenarios"][0]["inexact"] = 0
    elif kind in {"csv", "markdown"}:
        out["report"][kind] = "SYNTHETIC_FORGED"
        out["report"][kind + "_sha256"] = hashlib.sha256(b"SYNTHETIC_FORGED").hexdigest()
    elif kind == "provenance":
        out["report"]["provenance"]["text"] = "verified"
    elif kind == "request":
        out["request"]["voltage"] = "10"
    elif kind == "policy":
        out["policy"]["design_certification"] = True
    elif kind == "dependencies":
        out["dependencies"]["decimal-l0/1"] = "f" * 64
    else:
        out["implementation_revision"] = "f" * 64
    for item in out["scenarios"]:
        rehash(item)
    rehash(out["report"])
    assert not verified(rehash(out))


def test_source_dependency_pins_fail_closed(monkeypatch):
    args = [registry._DECIMAL_REVISION, registry._ENGINEERING_REVISION, registry._REPORT_REVISION]
    assert scenario.source_fingerprint(*args) == registry._SCENARIO_REVISION
    with pytest.raises(scenario.ScenarioFailure):
        scenario.render(request(), **{**REVISIONS, "expected_revision": "f" * 64})
    for dependency in ("engineering_revision", "report_revision", "calculation_revision"):
        changed = {**REVISIONS, dependency: "f" * 64}
        changed["expected_revision"] = scenario.source_fingerprint(
            changed["calculation_revision"], changed["engineering_revision"], changed["report_revision"])
        with pytest.raises(scenario.ScenarioFailure):
            scenario.render(request(), **changed)
    monkeypatch.setattr(engineering_calculation, "source_fingerprint", lambda _: "f" * 64)
    assert not verified({})


def test_ambient_context_concurrency_no_writes_network_processes(monkeypatch):
    req = request()
    original = copy.deepcopy(req)
    expected = render(req)
    with decimal.localcontext() as ctx:
        ctx.prec, ctx.rounding = 2, decimal.ROUND_UP
        ctx.traps[decimal.Inexact] = True
        ctx.flags[decimal.InvalidOperation] = True
        flags = dict(ctx.flags)
        assert render(req) == expected and verified(expected, req)
        assert ctx.prec == 2 and ctx.rounding == decimal.ROUND_UP and dict(ctx.flags) == flags
    assert req == original
    original_open = io.open

    def read_only(file, mode="r", *args, **kwargs):
        assert mode == "rb" and str(file).endswith(("scenario_report.py", "engineering_calculation.py",
                    "report_preview.py", "calculation_receipts.py", "deterministic_calculation.py"))
        return original_open(file, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Scenario report attempted an effect")

    with monkeypatch.context() as patch:
        patch.setattr(io, "open", read_only)
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(socket, "socket", forbidden)
        patch.setattr(subprocess, "Popen", forbidden)
        assert render(req) == expected and verified(expected, req)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: render(req), range(16))) == [expected] * 16


@pytest.mark.parametrize("boundary", ["handler", "output_verifier"])
def test_zero_physical_model_dispatch(db_session, monkeypatch, boundary):
    calls = []

    def forbidden(*args):
        with model_dispatch("ollama", "synthetic-denied"):
            calls.append(True)
        return {}

    spec = registry.TOOLS["dc_sweep_report"]
    monkeypatch.setitem(registry.TOOLS, "dc_sweep_report", replace(spec, **{boundary: forbidden}))
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "dc_sweep_report", request(), confirm=True)
        assert run.status == "failed" and run.output_json is None
        assert parent.max_calls == 3 and not parent.attempts and not calls


def test_registry_confirmation_disable_and_no_partial_failure_receipt(db_session):
    assert registry.run_tool(db_session, "dc_sweep_report", request()).status == "blocked"
    run = registry.run_tool(db_session, "dc_sweep_report", request(), confirm=True)
    assert run.status == "completed" and run.verified_output_hash == execution.digest(run.output_json)
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert registry.run_tool(db_session, "dc_sweep_report", request(), confirm=True).status == "blocked"
    permission_center.set_permission_level(db_session, "code_execution", "allowed")
    definition = db_session.query(ToolDefinition).filter_by(tool_name="dc_sweep_report").one()
    definition.enabled = False
    db_session.commit()
    assert registry.run_tool(db_session, "dc_sweep_report", request(), confirm=True).status == "blocked"
    definition.enabled = True
    db_session.commit()
    run = registry.run_tool(db_session, "dc_sweep_report", request({**DATA, "currents": ["1", "SYNTHETIC_BAD_VALUE"]}), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert "SYNTHETIC_BAD_VALUE" not in run.error_summary


@pytest.mark.parametrize("mode", ["recover", "forged", "revoked", "disabled", "cancelled"])
def test_durable_recovery_revalidates_authority_and_receipt(db_session, mode):
    plan = prepare(db_session)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    run = db_session.query(ToolRun).one()
    if mode == "forged":
        out = copy.deepcopy(run.output_json)
        out["report"]["csv"] = "forged"
        rehash(out["report"])
        run.output_json = rehash(out)
        run.verified_output_hash = execution.digest(run.output_json)
    elif mode == "revoked":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
    elif mode == "disabled":
        db_session.query(ToolDefinition).filter_by(tool_name="dc_sweep_report").one().enabled = False
    elif mode == "cancelled":
        plan.status = "cancelled"
    else:
        plan.steps[0].status, plan.status = "in_progress", "active"
    db_session.commit()
    if mode == "cancelled":
        with pytest.raises(ValueError, match="approved"):
            execution.resume(db_session, plan.id, confirm=True)
        assert db_session.get(Plan, plan.id).status == "cancelled"
    else:
        assert (execution.resume(db_session, plan.id, confirm=True)["status"] == "completed") is (mode == "recover")
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("recovered", [False, True])
def test_original_deadline_rechecked_after_semantic_verification(db_session, monkeypatch, recovered):
    spec = registry.TOOLS["dc_sweep_report"]
    late_enabled = []

    def late(req, output):
        ok = spec.output_verifier(req, output)
        if late_enabled:
            monkeypatch.setattr(time, "time", lambda: plan.execution_json["deadline"] + 1)
        return ok

    monkeypatch.setitem(registry.TOOLS, "dc_sweep_report", replace(spec, output_verifier=late))
    plan = prepare(db_session)
    if recovered:
        assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        plan.steps[0].status, plan.status = "in_progress", "active"
        db_session.commit()
    late_enabled.append(True)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] != "completed"
    assert db_session.query(ToolRun).one().status == ("completed" if recovered else "failed")


def test_budget_and_forged_handler_never_complete(db_session, monkeypatch):
    plan = prepare(db_session, budget=0)
    assert execution.resume(db_session, plan.id, confirm=True)["stop_reason"] == "tool_attempt_budget_exhausted"
    assert db_session.query(ToolRun).count() == 0
    spec = registry.TOOLS["dc_sweep_report"]
    out = render()
    out["policy"]["design_certification"] = True
    rehash(out)
    monkeypatch.setitem(registry.TOOLS, "dc_sweep_report", replace(spec, handler=lambda *args: out))
    run = registry.run_tool(db_session, "dc_sweep_report", request(), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert spec.durable and spec.replay_safe and not spec.cacheable and spec.model_free
