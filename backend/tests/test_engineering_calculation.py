"""Synthetic dimensional/numeric oracles and real registry/Task13 boundaries."""

import builtins
import copy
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
from app.services import calculation_receipts, permission_center, plan_engine
from app.services import engineering_calculation as engineering
from app.services import skill_execution as execution
from app.services import tool_registry as registry

CONVERT = {"mode": "convert", "value": "123.456789", "from_unit": "mm", "to_unit": "m"}
POWER = {"mode": "dc_power", "voltage": "12.5", "current": "0.2"}


def request(data=None):
    return {"engineering_json": json.dumps(CONVERT if data is None else data)}


def calculate(req=None):
    return engineering.calculate(request() if req is None else req,
                                 expected_revision=registry._ENGINEERING_REVISION,
                                 calculation_revision=registry._DECIMAL_REVISION)


def verified(req, output):
    return registry.output_verified(registry.TOOLS["engineering_calculate"], req, output)


def rehash(output):
    core = {k: v for k, v in output.items() if k != "receipt_sha256"}
    output["receipt_sha256"] = hashlib.sha256(calculation_receipts.canonical(core)).hexdigest()
    return output


def prepare(db, *, budget=1):
    skill = SkillPattern(name="Synthetic engineering skill")
    db.add(skill)
    db.commit()
    execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="engineering", tool="engineering_calculate",
                             inputs={"engineering_json": {"$param": "engineering_json"}})]))
    plan = execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-engineering", parameters=request(), max_tool_calls=budget,
        deadline_seconds=300))
    plan_engine.approve_plan(db, plan.id)
    return plan


def test_all_supported_conversions_against_exact_rational_oracle():
    # Independent explicit SI values, not the implementation's private unit table.
    dimensions = [{"mm": Fraction(1, 1000), "cm": Fraction(1, 100), "m": Fraction(1), "km": Fraction(1000)},
                  {"mV": Fraction(1, 1000), "V": Fraction(1), "kV": Fraction(1000)},
                  {"mA": Fraction(1, 1000), "A": Fraction(1), "kA": Fraction(1000)},
                  {"mW": Fraction(1, 1000), "W": Fraction(1), "kW": Fraction(1000)}]
    for dimension in dimensions:
        for source, a in dimension.items():
            for target, b in dimension.items():
                for value in ("-123.456789", "0.000001", "999999999999.999999"):
                    data = {"mode": "convert", "value": value, "from_unit": source, "to_unit": target}
                    req = request(data)
                    out = calculate(req)
                    exact = Fraction(value) * a / b
                    scaled = abs(exact) * 1000000
                    q, r = divmod(scaled.numerator, scaled.denominator)
                    q += 2 * r > scaled.denominator or (2 * r == scaled.denominator and q % 2 == 1)
                    expected = ("-" if exact < 0 and q else "") + f"{q // 1000000}.{q % 1000000:06d}"
                    assert out["quantity"]["value"] == expected
                    assert out["quantity"]["unit"] == target
                    assert out["inexact"] is (Fraction(expected) != exact)
                    assert verified(req, out)


@pytest.mark.parametrize("data,value,inexact,rounded", [
    (POWER, "2.500000", False, False),
    ({"mode": "dc_power", "voltage": "0.000001", "current": "0.000001"}, "0.000000", True, True),
    ({"mode": "dc_power", "voltage": "0.100000", "current": "0.100000"}, "0.010000", False, True),
    ({"mode": "dc_power", "voltage": "-0", "current": "1"}, "0.000000", False, False),
    ({**CONVERT, "value": "1.234565", "from_unit": "mV", "to_unit": "V"}, "0.001235", True, True),
    ({**CONVERT, "value": "0.0005", "from_unit": "mV", "to_unit": "V"}, "0.000000", True, True),
    ({**CONVERT, "value": "0.0015", "from_unit": "mV", "to_unit": "V"}, "0.000002", True, True),
    ({"mode": "dc_power", "voltage": "999999999999.999999", "current": "999999999999.999999"},
     "999999999999999998000000.000000", True, True),
])
def test_golden_meaning_precision_flags(data, value, inexact, rounded):
    output = calculate(request(data))
    assert output["quantity"]["value"] == value
    assert (output["inexact"], output["rounded"]) == (inexact, rounded)
    assert output["arithmetic"]["result"] == value
    if data["mode"] == "dc_power":
        assert output["quantity"]["unit"] == "W"
        assert output["quantity"]["input_units"] == {"voltage": "V", "current": "A"}


@pytest.mark.parametrize("data", [None, [], {}, {**POWER, "unit": "kV"},
    {**CONVERT, "from_unit": "V"}, {**CONVERT, "to_unit": "MM"},
    {**CONVERT, "from_unit": "mm/s"}, {**CONVERT, "to_unit": "C"},
    {**CONVERT, "value": 1}, {**CONVERT, "value": True},
    {**CONVERT, "value": "1e3"}, {**CONVERT, "value": "01"},
    {**CONVERT, "value": "1\n"}, {**CONVERT, "value": "٠"},
    {**CONVERT, "value": "0.0000001"}, {**CONVERT, "value": "1000000000000"},
    {**POWER, "voltage": "NaN"}, {**POWER, "mode": "eval"},
    {**POWER, "voltage": "SYNTHETIC_BAD_VALUE"}, {**POWER, "voltage": "1" * 21},
], ids=lambda x: str(type(x).__name__))
def test_invalid_input_fails_without_success_or_input_echo(data):
    with pytest.raises((engineering.EngineeringFailure, calculation_receipts.candidate.CalculationFailure)) as exc:
        calculate({"engineering_json": json.dumps(data)})
    assert "SYNTHETIC_BAD_VALUE" not in str(exc.value)


@pytest.mark.parametrize("req", [{}, [], {"engineering_json": 1},
    {"engineering_json": "{}", "extra": "no"},
    {"engineering_json": '{"mode":"convert","mode":"dc_power"}'},
    {"engineering_json": "[" * 1000}, {"engineering_json": " " * 1025},
    {"engineering_json": "é" * 600}, {"engineering_json": "\ud800"},
    {"engineering_json": "null"}, {"engineering_json": "NaN"}])
def test_wire_bounds_and_duplicates(req):
    with pytest.raises(engineering.EngineeringFailure):
        calculate(req)


@pytest.mark.parametrize("field,value", [("quantity", {"value": "999.000000", "unit": "V"}),
    ("implementation_revision", "f" * 64), ("inexact", 0), ("rounded", 1),
    ("policy", {"design_certification": True}), ("extra", True), ("input_sha256", "f" * 64)])
def test_rehashed_receipt_forgery_denied(field, value):
    output = calculate()
    output[field] = value
    assert not verified(request(), rehash(output))


def test_nested_arithmetic_forgery_and_unit_relabelling_denied():
    output = calculate()
    output["arithmetic"]["result"] = "999.000000"
    rehash(output["arithmetic"])
    output["quantity"]["value"] = "999.000000"
    assert not verified(request(), rehash(output))
    output = calculate()
    output["quantity"]["unit"] = "km"
    assert not verified(request(), rehash(output))
    output = calculate()
    assert not verified(request({**CONVERT, "value": "1"}), output)


def test_source_pin_and_decimal_dependency_fail_closed(monkeypatch):
    assert engineering.source_fingerprint(registry._DECIMAL_REVISION) == registry._ENGINEERING_REVISION
    with pytest.raises(engineering.EngineeringFailure):
        engineering.calculate(request(), expected_revision="f" * 64,
                              calculation_revision=registry._DECIMAL_REVISION)
    with pytest.raises(calculation_receipts.candidate.CalculationFailure):
        wrong = "f" * 64
        engineering.calculate(request(), expected_revision=engineering.source_fingerprint(wrong),
                              calculation_revision=wrong)
    monkeypatch.setattr(engineering, "source_fingerprint", lambda _: "f" * 64)
    assert not verified(request(), {})


def test_ambient_isolation_concurrency_and_no_effects(monkeypatch):
    req = request(POWER)
    original = copy.deepcopy(req)
    expected = calculate(req)
    with decimal.localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = decimal.ROUND_UP
        ctx.traps[decimal.Inexact] = True
        ctx.flags[decimal.InvalidOperation] = True
        flags = dict(ctx.flags)
        assert calculate(req) == expected
        assert verified(req, expected)
        assert ctx.prec == 2 and ctx.rounding == decimal.ROUND_UP and dict(ctx.flags) == flags
    assert req == original
    # Provenance source reads are intentional; deny all writes and external effects.
    original_open = io.open

    def read_only(file, mode="r", *args, **kwargs):
        assert mode == "rb" and str(file).endswith(("engineering_calculation.py", "calculation_receipts.py",
                                                  "deterministic_calculation.py"))
        return original_open(file, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected engineering effect")

    with monkeypatch.context() as patch:
        patch.setattr(io, "open", read_only)
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(socket, "socket", forbidden)
        patch.setattr(subprocess, "Popen", forbidden)
        assert calculate(req) == expected
        assert verified(req, expected)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: calculate(req), range(32))) == [expected] * 32


@pytest.mark.parametrize("boundary", ["handler", "output_verifier"])
def test_zero_physical_model_budget(db_session, monkeypatch, boundary):
    calls = []

    def forbidden(*args):
        with model_dispatch("ollama", "synthetic-denied"):
            calls.append(True)
        return {}

    spec = registry.TOOLS["engineering_calculate"]
    monkeypatch.setitem(registry.TOOLS, "engineering_calculate", replace(spec, **{boundary: forbidden}))
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "engineering_calculate", request(), confirm=True)
        assert run.status == "failed" and run.output_json is None
        assert parent.max_calls == 3 and not parent.attempts and not calls


def test_registry_success_denial_and_safe_failure(db_session):
    assert registry.run_tool(db_session, "engineering_calculate", request()).status == "blocked"
    run = registry.run_tool(db_session, "engineering_calculate", request(), confirm=True)
    assert run.status == "completed" and run.verified_output_hash == execution.digest(run.output_json)
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert registry.run_tool(db_session, "engineering_calculate", request(), confirm=True).status == "blocked"
    permission_center.set_permission_level(db_session, "code_execution", "allowed")
    definition = db_session.query(ToolDefinition).filter_by(tool_name="engineering_calculate").one()
    definition.enabled = False
    db_session.commit()
    assert registry.run_tool(db_session, "engineering_calculate", request(), confirm=True).status == "blocked"
    definition.enabled = True
    db_session.commit()
    run = registry.run_tool(db_session, "engineering_calculate", request({**CONVERT, "value": "SYNTHETIC_BAD_VALUE"}), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert "SYNTHETIC_BAD_VALUE" not in run.error_summary


@pytest.mark.parametrize("mode", ["recover", "forged", "revoked", "cancelled", "disabled"])
def test_durable_recovery_revalidates_receipt_and_authority(db_session, mode):
    plan = prepare(db_session)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    run = db_session.query(ToolRun).one()
    if mode == "forged":
        output = copy.deepcopy(run.output_json)
        output["quantity"]["unit"] = "kW"
        run.output_json = rehash(output)
        run.verified_output_hash = execution.digest(run.output_json)
    elif mode == "revoked":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
    elif mode == "disabled":
        db_session.query(ToolDefinition).filter_by(tool_name="engineering_calculate").one().enabled = False
    elif mode == "cancelled":
        plan.status = "cancelled"
    if mode == "recover":
        plan.steps[0].status, plan.status = "in_progress", "active"
    db_session.commit()
    if mode == "cancelled":
        with pytest.raises(ValueError, match="approved"):
            execution.resume(db_session, plan.id, confirm=True)
        assert db_session.get(Plan, plan.id).status == "cancelled"
    else:
        result = execution.resume(db_session, plan.id, confirm=True)
        assert (result["status"] == "completed") is (mode == "recover")
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("recovered", [False, True])
def test_verification_cannot_extend_original_deadline(db_session, monkeypatch, recovered):
    spec = registry.TOOLS["engineering_calculate"]
    late_enabled = []

    def late(req, output):
        ok = spec.output_verifier(req, output)
        if late_enabled:
            monkeypatch.setattr(time, "time", lambda: plan.execution_json["deadline"] + 1)
        return ok

    monkeypatch.setitem(registry.TOOLS, "engineering_calculate", replace(spec, output_verifier=late))
    plan = prepare(db_session)
    if recovered:
        assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        plan.steps[0].status, plan.status = "in_progress", "active"
        db_session.commit()
    late_enabled.append(True)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] != "completed"
    assert db_session.query(ToolRun).one().status == ("completed" if recovered else "failed")


def test_budget_admission_and_forged_handler(db_session, monkeypatch):
    plan = prepare(db_session, budget=0)
    assert execution.resume(db_session, plan.id, confirm=True)["stop_reason"] == "tool_attempt_budget_exhausted"
    assert db_session.query(ToolRun).count() == 0
    spec = registry.TOOLS["engineering_calculate"]
    forged = calculate()
    forged["quantity"]["unit"] = "V"
    rehash(forged)
    monkeypatch.setitem(registry.TOOLS, "engineering_calculate", replace(spec, handler=lambda *args: forged))
    run = registry.run_tool(db_session, "engineering_calculate", request(), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert spec.durable and spec.replay_safe and not spec.cacheable and spec.model_free
