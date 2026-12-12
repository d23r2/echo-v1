"""Independent fixed-point oracle and real Task13 mathematical worksheets."""
import builtins
import copy
import decimal
import io
import json
import os
import random
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import schemas
from app.models import Base, EvaluationResult, Plan, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import current_execution, execution_scope, model_dispatch
from app.services import evaluation_lab, permission_center, plan_engine
from app.services import mathematical_execution as math
from app.services import skill_execution as ex
from app.services import tool_registry as registry
from tests.test_skill_recovery import CHILD


def request(op="dot", left=None, right=None):
    if left is None:
        left, right = ["2", "3", "1"], ["4.5", "2", "10"]
    return {"operation": op, "left_json": json.dumps(left), "right_json": json.dumps(right)}


def calculate(req):
    return math.calculate(req, expected_revision=registry._MATH_REVISION, calculation_revision=registry._DECIMAL_REVISION)


def valid(req, rec):
    return math.verify(req, rec, expected_revision=registry._MATH_REVISION, calculation_revision=registry._DECIMAL_REVISION)


def rounded(value):
    # Integer-only independent half-even quantisation; no ambient Decimal context.
    value = Fraction(value)
    n, rem = divmod(abs(value.numerator) * 1000000, value.denominator)
    n += (2 * rem > value.denominator or (2 * rem == value.denominator and n % 2 == 1))
    a, b = divmod(n, 1000000)
    return ("-" if value < 0 and n else "") + f"{a}.{b:06d}"


def oracle(op, left, right):
    def add(a, b):
        return rounded(Fraction(a) + Fraction(b))

    def multiply(a, b):
        return rounded(Fraction(a) * Fraction(b))

    def total(items):
        result = "0"
        for x in items:
            result = add(result, x)
        return result

    if op == "add":
        return add(left, right)
    if op == "subtract":
        return rounded(Fraction(left) - Fraction(right))
    if op == "multiply":
        return multiply(left, right)
    if op == "divide":
        return rounded(Fraction(left) / Fraction(right))
    if op == "sum":
        return total(left)
    if op == "mean":
        return rounded(Fraction(total(left)) / len(left))
    if op == "dot":
        return total([multiply(a, b) for a, b in zip(left, right, strict=True)])
    if op == "matvec":
        return [oracle("dot", row, right) for row in left]
    answer = left[0]
    for coefficient in left[1:]:
        answer = add(multiply(answer, right), coefficient)
    return rounded(Fraction(answer))


@pytest.mark.parametrize("op,left,right,expected", [
    ("add", "0.1", "0.2", "0.300000"), ("subtract", "1", "2", "-1.000000"),
    ("multiply", "12.5", "4", "50.000000"), ("divide", "1", "3", "0.333333"),
    ("sum", ["1.000001", "-1", "0.000001"], None, "0.000002"),
    ("mean", ["1", "2", "2"], None, "1.666667"),
    ("dot", ["0.000001", "0.000001"], ["0.5", "0.5"], "0.000000"),
    ("matvec", [["1", "2"], ["3", "4"]], ["2", "1"], ["4.000000", "10.000000"]),
    ("polynomial", ["2", "-3", "1"], "4", "21.000000"),
    ("polynomial", ["-0"], "3", "0.000000"),
])
def test_independent_golden_operators(op, left, right, expected):
    req = request(op, left, right)
    rec = calculate(req)
    assert rec["result"] == expected == oracle(op, left, right)
    assert rec["result_json"] == json.dumps(expected, separators=(",", ":"))
    assert rec["scalar_result"] == (None if isinstance(expected, list) else expected)
    assert valid(req, rec)
    assert rec["operator_calls"] <= 32 and len(rec["arithmetic"]) <= 64
    assert len(ex.json.dumps(rec, sort_keys=True, separators=(",", ":")).encode()) <= 65536


def test_per_primitive_rounding_is_explicit_and_inexact_retained():
    rec = calculate(request("dot", ["0.000001", "0.000001"], ["0.5", "0.5"]))
    assert rec["result"] == "0.000000" and rec["inexact"] is True and rec["rounded"] is True
    assert rounded(Fraction(1, 1000000)) == "0.000001"  # Exact-final algebra intentionally differs.


def test_seeded_unrelated_inputs_match_independent_oracle():
    rng = random.Random(815)
    for _ in range(12):
        left = [f"{rng.randint(-99, 99)}.{rng.randint(0, 999999):06d}" for _ in range(4)]
        right = [str(rng.randint(-5, 5)) for _ in range(4)]
        for op, a, b in [("sum", left, None), ("mean", left, None), ("dot", left, right),
                         ("matvec", [left[:2], right[:2]], ["2", "-3"]),
                         ("polynomial", left, "0.5")]:
            req = request(op, a, b)
            rec = calculate(req)
            assert rec["result"] == oracle(op, a, b)
            assert valid(req, rec)


@pytest.mark.parametrize("op,left,right", [
    ("sum", [], None), ("dot", ["1"], ["1", "2"]), ("dot", ["1"] * 17, ["1"] * 17),
    ("matvec", [["1"], ["1", "2"]], ["1"]), ("matvec", [["1"]] * 5, ["1"]),
    ("matvec", [["1"] * 5], ["1"] * 5), ("polynomial", ["1"] * 9, "1"),
    ("polynomial", ["1"], ["1"]), ("sum", [True], None), ("sum", [1], None),
    ("mean", ["1"], "null"), ("add", {}, "1"), ("eval", "1", "1"),
])
def test_shape_and_operation_denials(op, left, right):
    with pytest.raises(math.MathematicsFailure, match="Invalid"):
        calculate(request(op, left, right))


@pytest.mark.parametrize("value", ["1e2", "+1", "01", "1\n", "NaN", "Infinity", "0.0000001",
                                   "1000000000000", "__import__('os')", "\u0661"])
def test_bad_numeric_strings_never_echoed(value):
    with pytest.raises(math.MathematicsFailure) as exc:
        calculate(request("sum", [value], None))
    assert exc.value.code == "INVALID_NUMBER"
    assert value not in str(exc.value)


def test_raw_json_duplicate_keys_nesting_and_byte_admission():
    for raw in ('{"x":1,"x":2}', '[' * 1000 + '0' + ']' * 1000, '"' + 'x' * 4000 + '"', '"NaN"', 'null'):
        with pytest.raises(math.MathematicsFailure):
            calculate({"operation": "sum", "left_json": raw, "right_json": "null"})
    with pytest.raises(math.MathematicsFailure):
        calculate({"operation": "add", "left_json": ' ' * 3000 + '"1"', "right_json": ' ' * 2000 + '"1"'})
    with pytest.raises(math.MathematicsFailure):
        calculate({"operation": "sum", "left_json": "[]", "right_json": "null", "path": "x"})


def test_maximum_work_and_intermediate_limits():
    rec = calculate(request("dot", ["1"] * 16, ["2"] * 16))
    assert rec["result"] == "32.000000" and len(rec["arithmetic"]) == 64 and valid(request("dot", ["1"] * 16, ["2"] * 16), rec)
    assert calculate(request("matvec", [["1"] * 4 for _ in range(4)], ["2"] * 4))["result"] == ["8.000000"] * 4
    assert calculate(request("add", "999999999999", "1"))["result"] == "1000000000000.000000"
    with pytest.raises(math.MathematicsFailure) as exc:
        calculate(request("sum", ["999999999999", "1", "0"], None))
    assert exc.value.code == "INTERMEDIATE_LIMIT"
    with pytest.raises(math.MathematicsFailure) as exc:
        calculate(request("divide", "1", "-0"))
    assert exc.value.code == "DIVISION_BY_ZERO"


@pytest.mark.parametrize("field", ["result", "scalar_result", "result_json", "policy", "count", "proof", "drop", "extra"])
def test_rehashed_forgery_rejected(field):
    req = request()
    rec = calculate(req)
    if field in {"result", "scalar_result", "result_json"}:
        rec[field] = "9.000000"
    elif field == "policy":
        rec["policy"] = {**rec["policy"], "max_vector": 99}
    elif field == "count":
        rec["input_checks"] = 1
    elif field == "proof":
        proof = rec["arithmetic"][-1]
        proof["result"] = "9.000000"
        proof["receipt_sha256"] = ex.digest({k: v for k, v in proof.items() if k != "receipt_sha256"})
    elif field == "drop":
        rec["arithmetic"].pop()
    else:
        rec["arithmetic"].append(copy.deepcopy(rec["arithmetic"][-1]))
    rec["receipt_sha256"] = ex.digest({k: v for k, v in rec.items() if k != "receipt_sha256"})
    assert not valid(req, rec)


def test_ambient_context_and_concurrency_are_isolated():
    req = request("mean", ["1", "2", "2"], None)
    expected = calculate(req)
    with decimal.localcontext() as ctx:
        ctx.prec, ctx.rounding = 2, decimal.ROUND_UP
        ctx.traps[decimal.Inexact] = True
        ctx.clear_flags()
        assert calculate(req) == expected
        assert ctx.prec == 2 and ctx.rounding == decimal.ROUND_UP and not any(ctx.flags.values())
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(x == expected for x in pool.map(calculate, [req] * 12))


def test_source_pin_and_dependency_revision_fail_closed():
    assert registry._MATH_REVISION == math.source_fingerprint(registry._DECIMAL_REVISION)
    with pytest.raises(math.MathematicsFailure, match="revision"):
        math.calculate(request(), expected_revision="0" * 64, calculation_revision=registry._DECIMAL_REVISION)
    with pytest.raises(math.MathematicsFailure, match="revision"):
        math.calculate(request(), expected_revision=registry._MATH_REVISION, calculation_revision="0" * 64)


def prepare(db, *, budget=2, attempts=1):
    skill = SkillPattern(name="Synthetic generic mathematical worksheet")
    db.add(skill)
    db.commit()
    one = request("matvec", [["1", "2"], ["3", "4"]], ["2", "1"])
    ex.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="transform", tool="mathematical_execute", inputs=one, max_attempts=attempts),
        schemas.SkillStepSpec(key="reduce", tool="mathematical_execute", depends_on=["transform"], max_attempts=attempts, inputs={
            "operation": "sum", "left_json": {"$step": "transform", "output": "result_json"}, "right_json": "null"})]))
    plan = ex.create_run(db, skill.id, schemas.SkillRunRequest(idempotency_key="synthetic-math-worksheet", max_tool_calls=budget))
    plan_engine.approve_plan(db, plan.id)
    return skill, plan


def test_real_worksheet_receipts_permissions_and_parent_accounting(db_session):
    _, plan = prepare(db_session)
    assert ex.resume(db_session, plan.id)["stop_reason"] == "permission_or_confirmation_required"
    with execution_scope(max_calls=3, db=db_session) as parent:
        result = ex.resume(db_session, plan.id, confirm=True)
        assert result["status"] == "completed" and parent.attempts == [] and parent.max_calls == 3
        assert current_execution() is parent
    run = db_session.get(ToolRun, result["steps"][-1]["run_id"])
    assert run.output_json["scalar_result"] == "14.000000"
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 2
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "blocked"


@pytest.mark.parametrize("boundary", ["handler", "verifier"])
def test_math_primitive_cannot_enter_model_transport(db_session, monkeypatch, boundary):
    states, transports = [], []

    def forbidden(*args, **kwargs):
        states.append(current_execution())
        with model_dispatch("ollama", "synthetic-forbidden"):
            transports.append(True)
        return {}

    monkeypatch.setattr(math.arithmetic, "calculate" if boundary == "handler" else "verify", forbidden)
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "mathematical_execute", request(), confirm=True)
        assert run.status == "failed" and parent.attempts == [] and parent.max_calls == 3
    assert states[0].max_calls == 0 and states[0].attempts == [] and transports == []


@pytest.mark.parametrize("mode", ["budget", "deadline", "cancelled", "disabled"])
def test_host_denial_and_limits(db_session, monkeypatch, mode):
    _, plan = prepare(db_session, budget=0 if mode == "budget" else 2)
    if mode == "deadline":
        limit = plan.execution_json["deadline"]
        monkeypatch.setattr(ex.time, "time", lambda: limit + 1)
    elif mode == "cancelled":
        plan.status = "cancelled"
        db_session.commit()
    elif mode == "disabled":
        registry.ensure_registered(db_session)
        db_session.query(ToolDefinition).filter_by(tool_name="mathematical_execute").update({"enabled": False})
        db_session.commit()
    if mode == "cancelled":
        with pytest.raises(ValueError, match="approved"):
            ex.resume(db_session, plan.id, confirm=True)
    else:
        assert ex.resume(db_session, plan.id, confirm=True)["status"] == "blocked"
    assert db_session.query(ToolRun).count() == 0


def test_scalar_result_binds_unchanged_decimal_tool(db_session):
    skill = SkillPattern(name="Synthetic scalar interop")
    db_session.add(skill)
    db_session.commit()
    ex.configure(db_session, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="total", tool="mathematical_execute", inputs=request()),
        schemas.SkillStepSpec(key="halve", tool="decimal_calculate", depends_on=["total"], inputs={
            "operation": "divide", "left": {"$step": "total", "output": "scalar_result"}, "right": "2"})]))
    plan = ex.create_run(db_session, skill.id, schemas.SkillRunRequest(idempotency_key="synthetic-scalar-interop", max_tool_calls=2))
    plan_engine.approve_plan(db_session, plan.id)
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "completed"
    assert db_session.get(ToolRun, result["steps"][-1]["run_id"]).output_json["result"] == "12.500000"


@pytest.mark.parametrize("window", ["completed", "effect"])
def test_fresh_process_worksheet_recovery(tmp_path, window):
    url = "sqlite:///" + (tmp_path / "mathematics.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            _, plan = prepare(db, budget=3, attempts=2)
            pid = plan.id
        source = CHILD.replace("ex.resume(db, sys.argv[2])", "ex.resume(db, sys.argv[2], confirm=True)")
        env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "HF_HUB_OFFLINE": "1"}
        child = subprocess.run([sys.executable, "-c", source, url, pid, window], env=env, text=True, capture_output=True, timeout=30)
        assert child.returncode == 23, child.stderr
        resumed = subprocess.run([sys.executable, "-c", source, url, pid, "resume"], env=env, text=True, capture_output=True, timeout=30)
        assert resumed.returncode == 0, resumed.stderr
        result = json.loads(resumed.stdout)
        assert result["status"] == "completed"
        with Session(engine) as db:
            assert db.query(ToolRun).count() == (2 if window == "completed" else 3)
            assert db.get(ToolRun, result["steps"][-1]["run_id"]).output_json["scalar_result"] == "14.000000"
    finally:
        engine.dispose()


def test_opt_in_lab_reuses_operators_for_unrelated_problems_and_isolates_domain(db_session):
    before = db_session.query(Plan).count(), db_session.query(SkillPattern).count(), db_session.query(ToolRun).count()
    run = evaluation_lab.run_evaluation(db_session, include_mathematics=True)
    results = db_session.query(EvaluationResult).filter_by(run_id=run.id).all()
    selected = [r for r in results if r.case_id.startswith("mathematics_")]
    assert len(selected) == 4 and all(r.status == "pass" for r in selected)
    assert before == (db_session.query(Plan).count(), db_session.query(SkillPattern).count(), db_session.query(ToolRun).count())
    assert all(r.observed_json["tool_reservations"] == 2 and r.observed_json["arithmetic_receipts"] > 0 for r in selected)



def test_calculate_and_replay_deny_external_effects(monkeypatch):
    real_open, real_io_open = builtins.open, io.open
    attempted = []

    def deny(*args, **kwargs):
        attempted.append(True)
        raise AssertionError("External effect forbidden")

    def readonly(original):
        def opened(file, mode="r", *args, **kwargs):
            if any(flag in mode for flag in "wax+"):
                return deny()
            return original(file, mode, *args, **kwargs)
        return opened

    monkeypatch.setattr(builtins, "open", readonly(real_open))
    monkeypatch.setattr(io, "open", readonly(real_io_open))
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(subprocess, "Popen", deny)
    monkeypatch.setattr(os, "system", deny)
    req = request()
    rec = calculate(req)
    assert valid(req, rec) and attempted == []


@pytest.mark.parametrize("payload", ["x" * 4097, [[[[[[[[[["x"]]]]]]]]]], 10**100, object(), float("nan")],
                         ids=["oversize-string", "deep-tree", "large-integer", "object", "nan"])
def test_malformed_persisted_receipt_is_bounded_and_rejected(payload):
    req = request()
    rec = calculate(req)
    rec["result"] = payload
    assert valid(req, rec) is False
