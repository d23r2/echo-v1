"""Bounded composition, synthetic receipts and existing real SQL execution only."""
import json
import os
import subprocess
import sys
from dataclasses import replace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import schemas
from app.models import Base, EvaluationResult, Plan, PlanDependency, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import current_execution, execution_scope, model_dispatch
from app.services import evaluation_lab, permission_center, plan_engine
from app.services import skill_execution as ex
from app.services import tool_registry as registry
from tests.test_skill_recovery import CHILD


def steps(ref=None):
    return [schemas.SkillStepSpec(key="sum", tool="decimal_calculate", inputs={
        "operation": "add", "left": "0.1", "right": "0.2"}),
        schemas.SkillStepSpec(key="product", tool="decimal_calculate", depends_on=["sum"], inputs={
            "operation": "multiply", "left": ref or {"$step": "sum", "output": "result"}, "right": "4"})]


def prepare(db, *, items=None, budget=2, attempts=1):
    skill = SkillPattern(name="Synthetic safe composition")
    db.add(skill)
    db.commit()
    items = items or steps()
    for item in items:
        item.max_attempts = attempts
    ex.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=items))
    plan = ex.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-safe-composition", max_tool_calls=budget))
    plan_engine.approve_plan(db, plan.id)
    return skill, plan


def complete(db):
    skill, plan = prepare(db)
    result = ex.resume(db, plan.id, confirm=True)
    assert result["status"] == "completed"
    return skill, plan, result


def test_exact_chain_provenance_idempotency_and_no_redispatch(db_session):
    skill, plan, result = complete(db_session)
    run = db_session.get(ToolRun, result["steps"][1]["run_id"])
    assert run.input_json == {"operation": "multiply", "left": "0.300000", "right": "4"}
    assert run.output_json["result"] == "1.200000"
    assert "composition_revision" in skill.executable_json
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 2
    assert all(s["reserved_attempts"] == 1 and not s["cache_hit"] for s in result["steps"])


@pytest.mark.parametrize("ref", [
    {"$step": "absent", "output": "result"}, {"$step": "product", "output": "result"},
    {"$step": "sum", "output": "result.path"}, {"$step": "sum", "output": "unknown"},
    {"$step": "sum", "output": "result", "extra": "x"}, {"$step": "sum"},
])
def test_invalid_reference_fails_at_configuration(db_session, ref):
    with pytest.raises(ValueError):
        prepare(db_session, items=steps(ref))
    assert db_session.query(ToolRun).count() == 0


def test_explicit_dependency_required(db_session):
    items = steps()
    items[1].depends_on = []
    with pytest.raises(ValueError, match="dependency"):
        prepare(db_session, items=items)


@pytest.mark.parametrize("kind", ["legacy", "db_verifier", "cache", "model", "replay"])
def test_unreviewed_composition_rejected(db_session, monkeypatch, kind):
    items = steps()
    spec = registry.TOOLS["decimal_calculate"]
    if kind == "legacy":
        items[0] = schemas.SkillStepSpec(key="sum", tool="generate_claude_prompt", inputs={"task_description": "synthetic"})
    else:
        changes = {"db_verifier": {"verifier_uses_db": True}, "cache": {"cacheable": True},
                   "model": {"model_free": False}, "replay": {"replay_safe": False}}[kind]
        monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, **changes))
    with pytest.raises(ValueError):
        prepare(db_session, items=items)


@pytest.mark.parametrize("change", ["output", "input", "run", "hash", "dependency", "revision", "helper"])
def test_completed_chain_tampering_fails_closed(db_session, monkeypatch, change):
    _, plan, result = complete(db_session)
    source = plan.steps[0]
    run = db_session.get(ToolRun, result["steps"][0]["run_id"])
    if change == "output":
        output = {**run.output_json, "result": "0.300001"}
        output["receipt_sha256"] = ex.digest({k: v for k, v in output.items() if k != "receipt_sha256"})
        run.output_json = output
        run.verified_output_hash = ex.digest(output)
        source.execution_json = {**source.execution_json, "output_hash": run.verified_output_hash}
    elif change == "input":
        run.input_json = {"operation": "add", "left": "0.2", "right": "0.2"}
        run.output_json = registry.TOOLS["decimal_calculate"].handler(db_session, run.input_json)
        run.verified_output_hash = ex.digest(run.output_json)
        source.execution_json = {**source.execution_json, "output_hash": run.verified_output_hash}
    elif change == "run":
        other = ToolRun(tool_name="decimal_calculate", status="completed", input_json=run.input_json,
                        output_json=run.output_json, execution_fingerprint=run.execution_fingerprint,
                        verified_output_hash=run.verified_output_hash)
        db_session.add(other)
        db_session.flush()
        source.execution_json = {**source.execution_json, "result_run": other.id}
    elif change == "hash":
        source.execution_json = {**source.execution_json, "output_hash": "0" * 64}
    elif change == "dependency":
        db_session.query(PlanDependency).delete()
    elif change == "revision":
        spec = registry.TOOLS["decimal_calculate"]
        monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, contract_revision="changed"))
    else:
        monkeypatch.setattr(ex, "_composition_revision", lambda: "changed")
    db_session.commit()
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "blocked"
    assert db_session.query(ToolRun).filter_by(status="completed").count() == (3 if change == "run" else 2)


@pytest.mark.parametrize("kind", ["disabled", "permission", "confirmation"])
def test_fresh_authority_on_completed_replay(db_session, kind):
    _, plan, _ = complete(db_session)
    if kind == "disabled":
        db_session.query(ToolDefinition).filter_by(tool_name="decimal_calculate").update({"enabled": False})
        db_session.commit()
    elif kind == "permission":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
    result = ex.resume(db_session, plan.id, confirm=kind != "confirmation")
    assert result["stop_reason"] == "permission_or_confirmation_required"
    assert db_session.query(ToolRun).count() == 2


@pytest.mark.parametrize("budget", [0, 1])
def test_global_attempt_budget_not_increased(db_session, budget):
    _, plan = prepare(db_session, budget=budget)
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["stop_reason"] == "tool_attempt_budget_exhausted"
    assert db_session.query(ToolRun).count() == budget


@pytest.mark.parametrize("event", ["cancel", "deadline", "lease"])
def test_interruption_between_verification_and_dependent_dispatch(db_session, monkeypatch, event):
    _, plan = prepare(db_session)
    original = ex._composition_inputs

    def interrupt(db, current, step, confirm, *args):
        result = original(db, current, step, confirm, *args)
        if step.title == "product":
            if event == "cancel":
                db.get(Plan, current.id).status = "cancelled"
                db.commit()
            elif event == "lease":
                db.get(Plan, current.id).execution_token = "other-worker"
                db.commit()
            else:
                monkeypatch.setattr(ex.time, "time", lambda: current.execution_json["deadline"] + 1)
        return result

    # Pin the fixture resolver before configure, not bypass the source revision gate.
    monkeypatch.setattr(ex, "_composition_inputs", interrupt)
    skill = db_session.get(SkillPattern, plan.execution_json["skill_id"])
    contract = {**skill.executable_json, "composition_revision": ex._composition_revision()}
    skill.executable_json = contract
    plan.execution_json = {**plan.execution_json, "contract_hash": ex.digest(contract)}
    plan.execution_json = {**plan.execution_json, "binding_hash": ex._binding_hash(db_session, plan)}
    db_session.commit()
    if event in {"cancel", "lease"}:
        with pytest.raises(ValueError, match="ownership"):
            ex.resume(db_session, plan.id, confirm=True)
    else:
        assert ex.resume(db_session, plan.id, confirm=True)["stop_reason"] == "deadline_exceeded"
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("value", [True, {}, "x" * 4001, "\u00e9" * 2001], ids=["bool", "object", "ascii", "utf8"])
def test_output_scalar_limits_before_consumer(db_session, monkeypatch, value):
    spec = registry.TOOLS["decimal_calculate"]

    def handler(db, request):
        return {"result": value}

    def verifier(request, output):
        return True

    # Synthetic reviewed tool deliberately returns an invalid root type/size.
    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(
        spec, handler=handler, output_verifier=verifier, output_keys=("result",)))
    _, plan = prepare(db_session)
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["stop_reason"] == "composition_integrity_or_authority_failed"
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("window", ["completed", "effect"])
@pytest.mark.parametrize("target", ["producer", "consumer"])
def test_fresh_process_recovery_of_composed_chain(tmp_path, window, target):
    url = "sqlite:///" + (tmp_path / "composition.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            _, plan = prepare(db, budget=3, attempts=2)
            plan_id = plan.id
        child_source = CHILD.replace("ex.resume(db, sys.argv[2])", "ex.resume(db, sys.argv[2], confirm=True)")
        if target == "consumer":
            child_source = child_source.replace("original = registry.run_tool", "original = registry.run_tool\ncalls = 0")
            child_source = child_source.replace('    if mode == "completed":',
                '    global calls\n    calls += 1\n    if calls == 1:\n'
                '        return original(db, tool, inputs, confirm, prepared_run_id=prepared_run_id, deadline=deadline)\n'
                '    if mode == "completed":')
        env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "HF_HUB_OFFLINE": "1"}
        child = subprocess.run([sys.executable, "-c", child_source, url, plan_id, window],
                               env=env, text=True, capture_output=True, timeout=30)
        assert child.returncode == 23, child.stderr
        resumed = subprocess.run([sys.executable, "-c", child_source, url, plan_id, "resume"],
                                 env=env, text=True, capture_output=True, timeout=30)
        assert resumed.returncode == 0, resumed.stderr
        result = json.loads(resumed.stdout)
        assert result["status"] == "completed"
        with Session(engine) as db:
            runs = db.query(ToolRun).all()
            assert len(runs) == (2 if window == "completed" else 3)
            assert sum(r.status == "completed" for r in runs) == 2
            final = db.get(ToolRun, result["steps"][1]["run_id"])
            assert final.output_json["result"] == "1.200000"
    finally:
        engine.dispose()


def test_lab_opt_in_records_real_outcomes_without_fixture_pollution(db_session):
    before = db_session.query(Plan).count(), db_session.query(SkillPattern).count(), db_session.query(ToolRun).count()
    run = evaluation_lab.run_evaluation(db_session, include_composition=True)
    results = db_session.query(EvaluationResult).filter_by(run_id=run.id).all()
    composed = [r for r in results if r.case_id.startswith("skill_composition_")]
    assert len(results) == len(evaluation_lab.load_cases()) + 2
    assert len(composed) == 2 and all(r.status == "pass" for r in composed)
    assert before == (db_session.query(Plan).count(), db_session.query(SkillPattern).count(), db_session.query(ToolRun).count())


def test_parameter_and_literal_utf8_admission(db_session):
    items = steps()
    items[0].inputs["left"] = {"$param": "left"}
    skill = SkillPattern(name="Synthetic byte bound")
    db_session.add(skill)
    db_session.commit()
    ex.configure(db_session, skill.id, schemas.SkillExecutableSpec(version=1, steps=items))
    with pytest.raises(ValueError, match="large"):
        ex.create_run(db_session, skill.id, schemas.SkillRunRequest(
            idempotency_key="synthetic-utf8-bound", parameters={"left": "\u00e9" * 2001}))
    assert db_session.query(Plan).count() == 0


def test_legacy_manifest_hash_remains_exact(db_session):
    items = steps()[:1]
    skill, _ = prepare(db_session, items=items)
    expected = {"manifest": schemas.SkillExecutableSpec(version=1, steps=items).model_dump(),
                "revisions": {"decimal_calculate": ex.tool_revision("decimal_calculate")}}
    assert skill.executable_json == expected


@pytest.mark.parametrize("completed", [False, True])
def test_forged_success_never_repaired_by_redispatch(db_session, completed):
    _, plan, result = complete(db_session)
    step = plan.steps[-1]
    run = db_session.get(ToolRun, result["steps"][-1]["run_id"])
    output = {**run.output_json, "result": "9.000000"}
    output["receipt_sha256"] = ex.digest({k: v for k, v in output.items() if k != "receipt_sha256"})
    run.output_json = output
    run.verified_output_hash = ex.digest(output)
    if not completed:
        step.status = "in_progress"
    plan.status = "active"
    db_session.commit()
    assert ex.resume(db_session, plan.id, confirm=True)["stop_reason"] == "checkpoint_integrity_failed"
    assert db_session.query(ToolRun).count() == 2


def test_producer_disabled_during_replay_cannot_feed_consumer(db_session, monkeypatch):
    original = ex._verified
    armed = []

    def verify(run, spec, fingerprint):
        valid = original(run, spec, fingerprint)
        if armed and run and run.status == "completed":
            db_session.query(ToolDefinition).filter_by(tool_name="decimal_calculate").update({"enabled": False})
            db_session.commit()
        return valid

    monkeypatch.setattr(ex, "_verified", verify)
    _, plan = prepare(db_session)
    # Avoid replacing the source-bound resolver: arm on completion of the first step.
    original_complete = ex._complete

    def on_complete(db, step, *args):
        original_complete(db, step, *args)
        armed.append(True)

    monkeypatch.setattr(ex, "_complete", on_complete)
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "blocked"
    assert db_session.query(ToolRun).count() == 1


def test_composition_preserves_parent_zero_physical_model_attempts(db_session):
    _, plan = prepare(db_session)
    with execution_scope(max_calls=3, db=db_session) as parent:
        assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        assert current_execution() is parent and parent.max_calls == 3 and parent.attempts == []


def test_composed_handler_cannot_enter_model_transport(db_session, monkeypatch):
    spec = registry.TOOLS["decimal_calculate"]
    observed = []

    def forbidden(db, request):
        observed.append(current_execution())
        with model_dispatch("ollama", "synthetic-no-transport"):
            pytest.fail("Model transport entered")

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(spec, handler=forbidden))
    _, plan = prepare(db_session)
    with execution_scope(max_calls=3, db=db_session) as parent:
        assert ex.resume(db_session, plan.id, confirm=True)["stop_reason"] == "tool_failed_or_unverified"
        assert parent.attempts == [] and parent.max_calls == 3
    assert observed[0].max_calls == 0 and observed[0].attempts == []
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("text", ["x" * 4000, "\u00e9" * 2000], ids=["ascii-limit", "utf8-limit"])
def test_exact_scalar_byte_limit_accepted(db_session, monkeypatch, text):
    spec = registry.TOOLS["decimal_calculate"]

    def handler(db, request):
        return {"result": text}

    def verifier(request, output):
        return output == {"result": text}

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(
        spec, handler=handler, output_verifier=verifier, output_keys=("result",)))
    _, plan = prepare(db_session)
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 2


def test_twelve_step_chain_is_bounded_and_recoverable(db_session):
    items = [schemas.SkillStepSpec(key="step0", tool="decimal_calculate",
             inputs={"operation": "add", "left": "0", "right": "1"})]
    for i in range(1, 12):
        items.append(schemas.SkillStepSpec(key=f"step{i}", tool="decimal_calculate",
            depends_on=[f"step{i-1}"], inputs={"operation": "add", "right": "1",
                "left": {"$step": f"step{i-1}", "output": "result"}}))
    _, plan = prepare(db_session, items=items, budget=12)
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "completed"
    assert db_session.get(ToolRun, result["steps"][-1]["run_id"]).output_json["result"] == "12.000000"
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"
    assert db_session.query(ToolRun).count() == 12



def test_other_plan_run_cannot_be_substituted_even_with_replaced_reservation_list(db_session):
    skill, target, first = complete(db_session)
    other = ex.create_run(db_session, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-other-composition", max_tool_calls=2))
    plan_engine.approve_plan(db_session, other.id)
    second = ex.resume(db_session, other.id, confirm=True)
    assert second["status"] == "completed"
    foreign = db_session.get(ToolRun, second["steps"][0]["run_id"])
    own = db_session.get(ToolRun, first["steps"][0]["run_id"])
    assert foreign.input_json == own.input_json and foreign.output_json == own.output_json
    assert foreign.execution_fingerprint != own.execution_fingerprint
    source, consumer = target.steps
    source.execution_json = {**source.execution_json, "runs": [foreign.id],
                             "result_run": foreign.id, "output_hash": foreign.verified_output_hash}
    consumer.status = "pending"
    consumer.execution_json = {**consumer.execution_json, "runs": [], "result_run": None, "output_hash": None}
    target.status = "active"
    db_session.commit()
    assert ex.resume(db_session, target.id, confirm=True)["stop_reason"] == "checkpoint_integrity_failed"
    assert db_session.query(ToolRun).count() == 4  # no dependent dispatch
