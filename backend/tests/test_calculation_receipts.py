"""Real registry/SQL/Task13 replay, not standalone hash-only acceptance."""

import copy
import hashlib
import inspect
import json
import os
import subprocess
import sys
import time
from dataclasses import replace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import schemas
from app.db import Base
from app.models import Plan, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import current_execution, execution_scope, model_dispatch
from app.services import calculation_receipts as receipts
from app.services import deterministic_calculation as candidate
from app.services import permission_center, plan_engine
from app.services import skill_execution as execution
from app.services import tool_registry as registry
from tests.test_skill_recovery import CHILD

REQUEST = {"operation": "divide", "left": "1", "right": "3"}


def rehash(receipt):
    receipt["input_sha256"] = hashlib.sha256(receipts.canonical(
        {"contract": "decimal-l0/1", "request": receipt["request"]})).hexdigest()
    receipt["receipt_sha256"] = hashlib.sha256(receipts.canonical(
        {k: v for k, v in receipt.items() if k != "receipt_sha256"})).hexdigest()
    return receipt


def prepared(db, *, key="synthetic-decimal-request", budget=1, deadline=300, attempts=1):
    skill = SkillPattern(name="Synthetic decimal skill")
    db.add(skill)
    db.commit()
    execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="calculate", tool="decimal_calculate",
                             inputs={k: {"$param": k} for k in REQUEST}, max_attempts=attempts)]))
    plan = execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key=key, parameters=REQUEST, max_tool_calls=budget, deadline_seconds=deadline))
    plan_engine.approve_plan(db, plan.id)
    return skill, plan


def test_reviewed_source_pin_and_direct_registry_receipt(db_session):
    assert registry._DECIMAL_REVISION == receipts.source_fingerprint()
    run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True)
    assert run.status == "completed"
    assert run.verified_output_hash == execution.digest(run.output_json)
    assert receipts.verify(REQUEST, run.output_json, expected_revision=registry._DECIMAL_REVISION)


def test_direct_l0_run_preserves_caller_budget_and_has_no_model_attempts(db_session):
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True)
        assert run.status == "completed"
        assert current_execution() is parent
        assert parent.max_calls == 3 and parent.attempts == []


@pytest.mark.parametrize("boundary", ["handler", "verifier"])
def test_l0_rejects_model_dispatch_before_transport(db_session, monkeypatch, boundary):
    states, transports = [], []
    spec = registry.TOOLS["decimal_calculate"]

    def forbidden(*args):
        states.append(current_execution())
        with model_dispatch("ollama", "synthetic-no-transport"):
            transports.append(True)
        return {}

    change = {"handler": forbidden} if boundary == "handler" else {"output_verifier": forbidden}
    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, **change))
    with execution_scope(max_calls=3, db=db_session) as parent:
        run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True)
        assert run.status == "failed" and run.output_json is None
        assert parent.max_calls == 3 and parent.attempts == []
    assert len(states) == 1 and states[0].max_calls == 0 and states[0].attempts == []
    assert states[0].blocked_reason == "max_model_calls reached" and transports == []


def test_recovered_verifier_has_the_same_zero_model_boundary(monkeypatch):
    spec = registry.TOOLS["decimal_calculate"]
    receipt = receipts.calculate(REQUEST, expected_revision=registry._DECIMAL_REVISION)
    states = []

    def forbidden(request, output):
        states.append(current_execution())
        with model_dispatch("ollama", "synthetic-no-transport"):
            pytest.fail("Verifier entered transport")
        return True

    with execution_scope(max_calls=3) as parent:
        assert not registry.output_verified(replace(spec, output_verifier=forbidden), REQUEST, receipt)
        assert parent.max_calls == 3 and parent.attempts == []
    assert states[0].attempts == [] and states[0].max_calls == 0


def test_direct_numeric_deadline_expiring_during_calculation_has_no_success_receipt(db_session, monkeypatch):
    start = time.time()
    spec = registry.TOOLS["decimal_calculate"]

    def handler(db, request):
        receipt = spec.handler(db, request)
        monkeypatch.setattr(registry.time, "time", lambda: start + 2)
        return receipt

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, handler=handler))
    run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True, deadline=start + 1)
    assert run.status == "failed" and run.error_summary == "deadline_exceeded"
    assert run.output_json is None and run.verified_output_hash is None


def test_direct_numeric_inherits_expired_outer_deadline_before_handler(db_session, monkeypatch):
    calls = []
    spec = registry.TOOLS["decimal_calculate"]
    monkeypatch.setitem(registry.TOOLS, "decimal_calculate",
                        replace(spec, handler=lambda *args: calls.append(True)))
    with execution_scope(latency_ms=0):
        run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True)
    assert run.status == "failed" and calls == [] and run.output_json is None


@pytest.mark.parametrize("field,value", [
    ("result", "0.333334"), ("implementation_revision", "f" * 64),
    ("inexact", False), ("rounded", False), ("inexact", 1),
    ("policy", {"working_precision": 64.0, "scale": 6, "rounding": "ROUND_HALF_EVEN", "emin": -128, "emax": 128}),
    ("request", {"operation": "add", "left": "0.1", "right": "0.2"}),
])
def test_rehashed_forgery_fails_arithmetic_type_input_or_trusted_pin(field, value):
    receipt = receipts.calculate(REQUEST, expected_revision=registry._DECIMAL_REVISION)
    receipt[field] = value
    rehash(receipt)  # both attacker-controlled digests are now internally consistent
    assert not receipts.verify(REQUEST, receipt, expected_revision=registry._DECIMAL_REVISION)


def test_candidate_replacement_and_source_pin_mismatch_fail_closed(monkeypatch):
    monkeypatch.setattr(candidate, "calculate", lambda *args, **kwargs: {})
    with pytest.raises(candidate.CalculationFailure) as error:
        receipts.calculate(REQUEST, expected_revision=registry._DECIMAL_REVISION)
    assert error.value.code == "CONFIGURATION_ERROR"


def test_changed_helper_cannot_be_automatically_trusted(monkeypatch):
    monkeypatch.setattr(receipts, "source_fingerprint", lambda: "f" * 64)
    with pytest.raises(candidate.CalculationFailure) as error:
        receipts.calculate(REQUEST, expected_revision=registry._DECIMAL_REVISION)
    assert error.value.code == "CONFIGURATION_ERROR"


def test_forged_handler_output_never_becomes_completed(db_session, monkeypatch):
    receipt = receipts.calculate(REQUEST, expected_revision=registry._DECIMAL_REVISION)
    receipt["result"] = "0.333334"
    rehash(receipt)
    spec = registry.TOOLS["decimal_calculate"]
    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, handler=lambda db, request: receipt))
    run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True)
    assert run.status == "failed" and run.output_json is None and run.verified_output_hash is None


def test_recovery_rejects_rehashed_persisted_forgery(db_session):
    _, plan = prepared(db_session)
    first = execution.resume(db_session, plan.id, confirm=True)
    assert first["status"] == "completed"
    run = db_session.get(ToolRun, first["steps"][0]["run_id"])
    forged = copy.deepcopy(run.output_json)
    forged["result"] = "0.333334"
    run.output_json = rehash(forged)
    run.verified_output_hash = execution.digest(run.output_json)
    db_session.commit()
    assert execution.resume(db_session, plan.id, confirm=True)["stop_reason"] == "checkpoint_integrity_failed"
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("window", ["completed_step", "completed_run"])
def test_recovered_verification_cannot_complete_after_original_deadline(db_session, monkeypatch, window):
    spec = registry.TOOLS["decimal_calculate"]
    late = []
    deadline = []

    def verifier(request, output):
        valid = spec.output_verifier(request, output)
        if late:
            monkeypatch.setattr(execution.time, "time", lambda: deadline[0] + 1)
        return valid

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, output_verifier=verifier))
    _, plan = prepared(db_session)
    deadline.append(plan.execution_json["deadline"])
    result = execution.resume(db_session, plan.id, confirm=True)
    run = db_session.get(ToolRun, result["steps"][0]["run_id"])
    receipt, proof_hash = copy.deepcopy(run.output_json), run.verified_output_hash
    if window == "completed_run":
        plan.steps[0].status = "in_progress"  # durable receipt exists, step commit absent
        plan.status = "active"
        db_session.commit()
    late.append(True)
    result = execution.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "blocked" and result["stop_reason"] == "deadline_exceeded"
    assert db_session.query(ToolRun).count() == 1
    db_session.refresh(run)
    assert run.status == "completed" and run.output_json == receipt
    assert run.verified_output_hash == proof_hash
    assert result["steps"][0]["reserved_attempts"] == 1


@pytest.mark.parametrize("window", ["completed", "effect"])
def test_numeric_fresh_process_recovery_reuses_verified_or_bounded_pure_replay(tmp_path, window):
    url = "sqlite:///" + (tmp_path / "decimal-recovery.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _, plan = prepared(db, budget=2, attempts=2)
        plan_id = plan.id
    # Reuse Task13's existing crash harness, supplying numeric confirmation.
    child_source = CHILD.replace("ex.resume(db, sys.argv[2])",
                                 "ex.resume(db, sys.argv[2], confirm=True)")
    env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "WEB_SEARCH_ENABLED": "false",
           "WIKI_SEARCH_ENABLED": "false", "RSS_SEARCH_ENABLED": "false",
           "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    try:
        child = subprocess.run([sys.executable, "-c", child_source, url, plan_id, window],
                               env=env, text=True, capture_output=True, timeout=30)
        assert child.returncode == 23, child.stderr
        with Session(engine) as db:
            assert db.get(Plan, plan_id).execution_token is not None
            assert db.query(ToolRun).count() == 1
        resumed = subprocess.run([sys.executable, "-c", child_source, url, plan_id, "resume"],
                                 env=env, text=True, capture_output=True, timeout=30)
        assert resumed.returncode == 0, resumed.stderr
        result = json.loads(resumed.stdout)
        assert result["status"] == "completed"
        with Session(engine) as db:
            runs = db.query(ToolRun).all()
            assert len(runs) == (1 if window == "completed" else 2)
            completed = [run for run in runs if run.status == "completed"]
            assert len(completed) == 1
            run = completed[0]
            assert run.verified_output_hash == execution.digest(run.output_json)
            assert receipts.verify(REQUEST, run.output_json, expected_revision=registry._DECIMAL_REVISION)
            if window == "effect":
                assert any(run.status == "interrupted_unknown" for run in runs)
            print(json.dumps({"phase01_recovery": window, "status": result["status"],
                              "run_count": len(runs), "run_statuses": sorted(r.status for r in runs),
                              "reserved_attempts": result["steps"][0]["reserved_attempts"],
                              "receipt_sha256": run.output_json["receipt_sha256"],
                              "verified_output_hash": run.verified_output_hash}))
    finally:
        engine.dispose()


def test_permission_confirmation_disabled_and_completed_replay(db_session):
    _, plan = prepared(db_session)
    assert execution.resume(db_session, plan.id)["stop_reason"] == "permission_or_confirmation_required"
    assert db_session.query(ToolRun).count() == 0
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 1
    permission_center.set_permission_level(db_session, "code_execution", "disabled")
    assert execution.resume(db_session, plan.id, confirm=True)["stop_reason"] == "permission_or_confirmation_required"


def test_disabled_tool_and_deadline_before_direct_dispatch(db_session):
    registry.ensure_registered(db_session)
    definition = db_session.query(ToolDefinition).filter_by(tool_name="decimal_calculate").one()
    definition.enabled = False
    db_session.commit()
    assert registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True).status == "blocked"
    definition.enabled = True
    db_session.commit()
    run = registry.run_tool(db_session, "decimal_calculate", REQUEST, confirm=True, deadline=time.time() - 1)
    assert run.status == "blocked" and run.error_summary == "deadline_exceeded" and run.output_json is None


@pytest.mark.parametrize("kind", ["budget", "deadline", "cancelled"])
def test_no_dispatch_after_budget_deadline_or_cancellation(db_session, monkeypatch, kind):
    _, plan = prepared(db_session, budget=0 if kind == "budget" else 1, deadline=1)
    if kind == "deadline":
        now = time.time()
        monkeypatch.setattr(execution.time, "time", lambda: now + 5)
    if kind == "cancelled":
        plan.status = "cancelled"
        db_session.commit()
        with pytest.raises(ValueError, match="approved"):
            execution.resume(db_session, plan.id, confirm=True)
    else:
        result = execution.resume(db_session, plan.id, confirm=True)
        assert result["stop_reason"] == ("tool_attempt_budget_exhausted" if kind == "budget" else "deadline_exceeded")
    assert db_session.query(ToolRun).count() == 0


def test_cancellation_during_calculation_does_not_complete_plan(db_session, monkeypatch):
    _, plan = prepared(db_session)
    spec = registry.TOOLS["decimal_calculate"]
    def handler(db, request):
        receipt = spec.handler(db, request)
        db.get(Plan, plan.id).status = "cancelled"
        db.commit()
        return receipt
    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, handler=handler))
    # Plan was pinned before replacing handler; model this approved handler for this fixture only.
    step = plan.steps[0]
    step.execution_json = {**step.execution_json, "revision": execution.tool_revision("decimal_calculate")}
    plan.execution_json = {**plan.execution_json, "binding_hash": execution._binding_hash(db_session, plan)}
    db_session.commit()
    with pytest.raises(ValueError, match="ownership"):
        execution.resume(db_session, plan.id, confirm=True)
    assert db_session.get(Plan, plan.id).status == "cancelled"
    assert db_session.query(ToolRun).one().status == "completed"  # arithmetic actually finished
    with pytest.raises(ValueError, match="approved"):
        execution.resume(db_session, plan.id, confirm=True)


def test_existing_durable_revision_hashes_unchanged_and_numeric_cache_off():
    for name, spec in registry.TOOLS.items():
        if not spec.durable or spec.output_verifier is not None:
            continue
        original = {"name": name, "implementation": inspect.getsource(spec.handler),
                    "schema": spec.input_schema, "permission": spec.permission_key,
                    "risk": spec.risk_level, "confirm": spec.requires_confirmation,
                    "replay": spec.replay_safe, "cache": spec.cacheable, "outputs": spec.output_keys}
        assert execution.tool_revision(name) == execution.digest(original)
    assert registry.TOOLS["decimal_calculate"].cacheable is False
