"""Synthetic geometry/DXF grammar and real registry/Task13 envelope checks."""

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
from app.services import cad_preview as cad
from app.services import calculation_receipts, permission_center, plan_engine
from app.services import skill_execution as execution
from app.services import tool_registry as registry

DATA = {"width_mm": "12.5", "height_mm": "4"}


def request(data=None):
    return {"cad_json": json.dumps(DATA if data is None else data)}


def preview(req=None):
    return cad.preview(request() if req is None else req, expected_revision=registry._CAD_REVISION,
                       calculation_revision=registry._DECIMAL_REVISION)


def verified(out, req=None):
    return registry.output_verified(registry.TOOLS["rectangle_cad_preview"], request() if req is None else req, out)


def rehash(out):
    core = {k: v for k, v in out.items() if k != "receipt_sha256"}
    out["receipt_sha256"] = hashlib.sha256(calculation_receipts.canonical(core)).hexdigest()
    return out


def prepare(db, *, budget=1):
    skill = SkillPattern(name="Synthetic CAD preview skill")
    db.add(skill)
    db.commit()
    execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="sketch", tool="rectangle_cad_preview",
                             inputs={"cad_json": {"$param": "cad_json"}})]))
    plan = execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-cad-preview", parameters=request(), max_tool_calls=budget,
        deadline_seconds=300))
    plan_engine.approve_plan(db, plan.id)
    return plan


def parse_fixed_dxf(text):
    # Independent strict parser of the permitted candidate subset, no CAD kernel.
    lines = text.splitlines()
    assert len(lines) % 2 == 0 and text.endswith("\n")
    pairs = list(zip(lines[::2], lines[1::2], strict=True))
    assert all(code.isascii() and code.isdecimal() for code, _ in pairs)
    assert pairs[:9] == [("0", "SECTION"), ("2", "HEADER"), ("9", "$ACADVER"), ("1", "AC1015"),
                         ("9", "$INSUNITS"), ("70", "4"), ("0", "ENDSEC"),
                         ("0", "SECTION"), ("2", "ENTITIES")]
    assert pairs[9:15] == [("0", "LWPOLYLINE"), ("100", "AcDbEntity"), ("8", "0"),
                           ("100", "AcDbPolyline"), ("90", "4"), ("70", "1")]
    assert pairs[-2:] == [("0", "ENDSEC"), ("0", "EOF")]
    coordinates = pairs[15:-2]
    assert len(coordinates) == 8
    vertices = []
    for i in range(0, 8, 2):
        assert (coordinates[i][0], coordinates[i + 1][0]) == ("10", "20")
        vertices.append((Fraction(coordinates[i][1]), Fraction(coordinates[i + 1][1])))
    return vertices


def test_geometry_numeric_receipts_and_dxf_subset_agree():
    out = preview()
    assert verified(out)
    expected = [(0, 0), (Fraction("12.5"), 0), (Fraction("12.5"), 4), (0, 4)]
    assert parse_fixed_dxf(out["dxf"]) == expected
    assert [(Fraction(x), Fraction(y)) for x, y in out["geometry"]["vertices_mm"]] == expected
    assert out["geometry"]["closed"] is True
    assert out["quantities"] == {"area": {"value": "50.000000", "unit": "mm2", "inexact": False, "rounded": False},
                                 "perimeter": {"value": "33.000000", "unit": "mm", "inexact": False, "rounded": False}}
    assert out["dxf_sha256"] == hashlib.sha256(out["dxf"].encode("ascii")).hexdigest()
    assert out["policy"]["native_import_verified"] is False
    assert out["policy"]["design_certification"] is False


@pytest.mark.parametrize("width,height", [("0.000001", "0.000001"),
    ("999999.999999", "999999.999999"), ("0.100000", "0.100000"),
    ("0.000001", "0.5"), ("0.000003", "0.5"), ("2", "3.123456")])
def test_exact_geometry_oracle_quantisation_and_area_flags(width, height):
    data = {"width_mm": width, "height_mm": height}
    out = preview(request(data))
    assert verified(out, request(data))
    points = parse_fixed_dxf(out["dxf"])
    # Signed shoelace area: independent geometry-based numerical oracle.
    area = sum(x * y1 - x1 * y for (x, y), (x1, y1) in zip(points, points[1:] + points[:1], strict=True)) / 2
    assert area == Fraction(width) * Fraction(height) > 0
    scaled = area * 1000000
    q, r = divmod(scaled.numerator, scaled.denominator)
    q += 2 * r > scaled.denominator or (2 * r == scaled.denominator and q % 2 == 1)
    assert out["quantities"]["area"]["value"] == f"{q // 1000000}.{q % 1000000:06d}"
    assert out["quantities"]["area"]["inexact"] is (Fraction(q, 1000000) != area)
    assert Fraction(out["quantities"]["perimeter"]["value"]) == 2 * (Fraction(width) + Fraction(height))
    assert len(calculation_receipts.canonical(out)) <= 8192
    if width == height == "0.100000":
        assert out["quantities"]["area"]["rounded"] is True
        assert out["quantities"]["area"]["inexact"] is False


@pytest.mark.parametrize("value", ["0", "0.000000", "-0", "-1", "+1", "01", "1.", ".5", "1e3", "NaN",
    "Infinity", "1000000", "0.0000001", "1\n", "١", "1 " , "1" * 100,
    "0\n0\nSCRIPT", "SYNTHETIC_BAD_VALUE", None, True, 1, {}, []])
def test_bad_dimensions_cannot_be_dxf_or_expression_injection(value):
    with pytest.raises(cad.CadFailure) as exc:
        preview(request({**DATA, "width_mm": value}))
    assert "SYNTHETIC_BAD_VALUE" not in str(exc.value)


@pytest.mark.parametrize("req", [{}, [], {"cad_json": True}, {"cad_json": "{}", "extra": "no"},
    {"cad_json": '{"width_mm":"1","width_mm":"2","height_mm":"3"}'},
    {"cad_json": json.dumps({**DATA, "path": "synthetic.dxf"})},
    {"cad_json": json.dumps({**DATA, "unit": "in"})},
    {"cad_json": " " * 1025}, {"cad_json": "é" * 600},
    {"cad_json": "[" * 1000}, {"cad_json": "\ud800"}, {"cad_json": "null"}])
def test_wire_limits_exact_fields_and_duplicates(req):
    with pytest.raises(cad.CadFailure):
        preview(req)


@pytest.mark.parametrize("kind", ["point", "open", "unit", "numeric", "order", "missing", "extra",
    "dxf", "native", "certified", "flags", "revision"])
def test_fully_rehashed_geometry_arithmetic_and_dxf_forgery_rejected(kind):
    out = preview()
    if kind == "point":
        out["geometry"]["vertices_mm"][1][0] = "999.000000"
    elif kind == "open":
        out["geometry"]["closed"] = False
    elif kind == "unit":
        out["quantities"]["perimeter"]["unit"] = "m"
    elif kind == "numeric":
        out["arithmetic"][0]["result"] = "999.000000"
        out["quantities"]["area"]["value"] = "999.000000"
    elif kind == "order":
        out["arithmetic"].reverse()
    elif kind == "missing":
        out["arithmetic"].pop()
    elif kind == "extra":
        out["arithmetic"].append(out["arithmetic"][0])
    elif kind == "dxf":
        out["dxf"] = out["dxf"].replace("12.500000", "13.500000")
    elif kind in {"native", "certified"}:
        out["policy"]["native_import_verified" if kind == "native" else "design_certification"] = True
    elif kind == "flags":
        out["quantities"]["area"]["inexact"] = 0
    else:
        out["implementation_revision"] = "f" * 64
    for receipt in out["arithmetic"]:
        rehash(receipt)
    out["dxf_sha256"] = hashlib.sha256(out["dxf"].encode()).hexdigest()
    assert not verified(rehash(out))


def test_source_pin_decimal_reuse_and_request_binding(monkeypatch):
    assert cad.source_fingerprint(registry._DECIMAL_REVISION) == registry._CAD_REVISION
    out = preview()
    assert not verified(out, request({**DATA, "height_mm": "5"}))
    with pytest.raises(cad.CadFailure):
        cad.preview(request(), expected_revision="f" * 64, calculation_revision=registry._DECIMAL_REVISION)
    wrong = "f" * 64
    with pytest.raises(calculation_receipts.candidate.CalculationFailure):
        cad.preview(request(), expected_revision=cad.source_fingerprint(wrong), calculation_revision=wrong)
    monkeypatch.setattr(cad, "source_fingerprint", lambda _: "f" * 64)
    assert not verified(out)


def test_ambient_concurrency_and_effect_denial(monkeypatch):
    req, expected = request(), preview()
    original = copy.deepcopy(req)
    with decimal.localcontext() as ctx:
        ctx.prec, ctx.rounding = 2, decimal.ROUND_DOWN
        ctx.traps[decimal.Inexact] = True
        ctx.flags[decimal.InvalidOperation] = True
        flags = dict(ctx.flags)
        assert preview(req) == expected and verified(expected)
        assert ctx.prec == 2 and ctx.rounding == decimal.ROUND_DOWN and dict(ctx.flags) == flags
    assert req == original
    original_open = io.open

    def read_only(file, mode="r", *args, **kwargs):
        assert mode == "rb" and str(file).endswith(("cad_preview.py", "calculation_receipts.py", "deterministic_calculation.py"))
        return original_open(file, mode, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("CAD preview attempted an effect")

    with monkeypatch.context() as patch:
        patch.setattr(io, "open", read_only)
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(socket, "socket", forbidden)
        patch.setattr(subprocess, "Popen", forbidden)
        assert preview(req) == expected and verified(expected)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: preview(req), range(16))) == [expected] * 16


@pytest.mark.parametrize("boundary", ["handler", "output_verifier"])
def test_zero_physical_model_dispatch(db_session, monkeypatch, boundary):
    calls = []

    def forbidden(*args):
        with model_dispatch("ollama", "synthetic-denied"):
            calls.append(True)
        return {}

    spec = registry.TOOLS["rectangle_cad_preview"]
    monkeypatch.setitem(registry.TOOLS, "rectangle_cad_preview", replace(spec, **{boundary: forbidden}))
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "rectangle_cad_preview", request(), confirm=True)
        assert run.status == "failed" and run.output_json is None
        assert parent.max_calls == 3 and not parent.attempts and not calls


def test_registry_confirmation_disabled_and_safe_failure(db_session):
    assert registry.run_tool(db_session, "rectangle_cad_preview", request()).status == "blocked"
    run = registry.run_tool(db_session, "rectangle_cad_preview", request(), confirm=True)
    assert run.status == "completed" and run.verified_output_hash == execution.digest(run.output_json)
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert registry.run_tool(db_session, "rectangle_cad_preview", request(), confirm=True).status == "blocked"
    permission_center.set_permission_level(db_session, "code_execution", "allowed")
    definition = db_session.query(ToolDefinition).filter_by(tool_name="rectangle_cad_preview").one()
    definition.enabled = False
    db_session.commit()
    assert registry.run_tool(db_session, "rectangle_cad_preview", request(), confirm=True).status == "blocked"
    definition.enabled = True
    db_session.commit()
    run = registry.run_tool(db_session, "rectangle_cad_preview", request({**DATA, "width_mm": "SYNTHETIC_BAD_VALUE"}), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert "SYNTHETIC_BAD_VALUE" not in run.error_summary


@pytest.mark.parametrize("mode", ["recover", "forged", "revoked", "cancelled"])
def test_durable_recovery_revalidates_receipt_authority(db_session, mode):
    plan = prepare(db_session)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    run = db_session.query(ToolRun).one()
    if mode == "forged":
        out = copy.deepcopy(run.output_json)
        out["geometry"]["closed"] = False
        run.output_json = rehash(out)
        run.verified_output_hash = execution.digest(run.output_json)
    elif mode == "revoked":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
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
def test_original_deadline_checked_after_verification(db_session, monkeypatch, recovered):
    spec = registry.TOOLS["rectangle_cad_preview"]
    late_enabled = []

    def late(req, output):
        ok = spec.output_verifier(req, output)
        if late_enabled:
            monkeypatch.setattr(time, "time", lambda: plan.execution_json["deadline"] + 1)
        return ok

    monkeypatch.setitem(registry.TOOLS, "rectangle_cad_preview", replace(spec, output_verifier=late))
    plan = prepare(db_session)
    if recovered:
        assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        plan.steps[0].status, plan.status = "in_progress", "active"
        db_session.commit()
    late_enabled.append(True)
    assert execution.resume(db_session, plan.id, confirm=True)["status"] != "completed"
    assert db_session.query(ToolRun).one().status == ("completed" if recovered else "failed")


def test_no_attempt_budget_or_false_handler_success(db_session, monkeypatch):
    plan = prepare(db_session, budget=0)
    assert execution.resume(db_session, plan.id, confirm=True)["stop_reason"] == "tool_attempt_budget_exhausted"
    assert db_session.query(ToolRun).count() == 0
    spec = registry.TOOLS["rectangle_cad_preview"]
    out = preview()
    out["dxf"] = "forged"
    rehash(out)
    monkeypatch.setitem(registry.TOOLS, "rectangle_cad_preview", replace(spec, handler=lambda *args: out))
    run = registry.run_tool(db_session, "rectangle_cad_preview", request(), confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None
    assert spec.durable and spec.replay_safe and not spec.cacheable and spec.model_free
