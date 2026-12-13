"""Synthetic bounded specialist execution; no models, user data or CAD runtime."""
import copy
import json
import os
import subprocess
import sys
from dataclasses import replace

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import schemas
from app.models import Base, Plan, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import current_execution, execution_scope, model_dispatch
from app.services import evaluation_lab, plan_engine
from app.services import skill_execution as ex
from app.services import specialist_execution as specialist
from app.services import tool_registry as registry
from tests.test_skill_recovery import CHILD


def payload(**changes):
    meta = dict(role="reasoning", objective="Synthetic decimal chain",
                demonstrated_gap="Reusable exact chained calculation",
                expected_benefit="Two deterministic operations without inference",
                output_step="product", max_tool_calls=2, deadline_seconds=60)
    meta.update(changes)
    return schemas.SkillExecutableSpec(version=1, specialist=schemas.SpecialistContract(**meta), steps=[
        schemas.SkillStepSpec(key="sum", tool="decimal_calculate",
                             inputs={"operation": "add", "left": "0.1", "right": "0.2"}),
        schemas.SkillStepSpec(key="product", tool="decimal_calculate", depends_on=["sum"],
                             inputs={"operation": "multiply", "left": {"$step": "sum", "output": "result"},
                                     "right": "4"}),
    ])


def prepare(db, *, spec=None, budget=2, deadline=60):
    skill = SkillPattern(name="Synthetic specialist")
    db.add(skill)
    db.commit()
    ex.configure(db, skill.id, spec or payload())
    request = schemas.SkillRunRequest(idempotency_key="synthetic-specialist-run", max_tool_calls=budget,
                                     deadline_seconds=deadline)
    plan = ex.create_run(db, skill.id, request)
    plan_engine.approve_plan(db, plan.id)
    return skill, plan, request


def test_existing_composition_revision_is_unchanged(db_session):
    # Freeze exact approved base helper source, not a regenerated implementation expectation.
    assert ex._composition_revision() == "6935551e11eedd7a9ecdd10b425367f41c93077ca23b6f57289f33872d7e6244"
    old = schemas.SkillExecutableSpec(version=1, steps=payload().steps)
    skill = SkillPattern(name="Legacy manifest")
    db_session.add(skill)
    db_session.commit()
    ex.configure(db_session, skill.id, old)
    assert "specialist" not in skill.executable_json["manifest"]
    assert "specialist_revision" not in skill.executable_json


def test_verified_handoff_replays_without_new_budget_or_dispatch(db_session):
    skill, plan, request = prepare(db_session)
    first = ex.resume(db_session, plan.id, confirm=True)
    packet = first["specialist"]
    assert packet["outcome"] == "verified" and packet["level"] == "L0"
    assert packet["reserved_tool_calls"] == 2 and packet["remaining_tool_calls"] == 0
    assert packet["physical_model_calls"] == 0 and packet["role"] == "reasoning"
    assert len(packet["evidence"]) == 2
    run = db_session.get(ToolRun, first["steps"][-1]["run_id"])
    assert run.output_json["result"] == "1.200000"
    assert ex.create_run(db_session, skill.id, request).id == plan.id
    assert ex.resume(db_session, plan.id, confirm=True)["specialist"] == packet
    assert specialist.handoff(db_session, plan.id, confirm=True) == packet
    assert db_session.query(ToolRun).count() == 2
    assert packet["receipt_sha256"] == ex.digest({k: v for k, v in packet.items() if k != "receipt_sha256"})


@pytest.mark.parametrize("field,value", [
    ("contract", "specialist-l0/2"), ("role", "administrator"),
    ("role", "cloud"), ("objective", " "), ("demonstrated_gap", ""),
    ("expected_benefit", "x" * 501), ("max_tool_calls", True),
    ("max_tool_calls", 13), ("deadline_seconds", 301), ("output_step", "../path"),
    ("source", "unapproved"), ("cloud_allowed", True),
])
def test_strict_contract_denials(field, value):
    with pytest.raises(ValidationError):
        payload(**{field: value})


@pytest.mark.parametrize("kind", ["last", "unrelated", "retry", "model", "side_effect"])
def test_contract_scope_denied_before_any_execution(db_session, monkeypatch, kind):
    spec = payload()
    if kind == "last":
        spec.specialist.output_step = "sum"
    elif kind == "unrelated":
        spec.steps[-1].depends_on = []
    elif kind == "retry":
        spec.steps[0].max_attempts = 2
    elif kind == "model":
        old = registry.TOOLS["decimal_calculate"]
        monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(old, model_free=False))
    else:
        spec.steps[0] = schemas.SkillStepSpec(key="sum", tool="create_task", inputs={"title": "synthetic"})
    with pytest.raises(ValueError):
        prepare(db_session, spec=spec)
    assert db_session.query(ToolRun).count() == 0


@pytest.mark.parametrize("budget,deadline", [(3, 60), (2, 61)])
def test_contract_caps_are_not_silently_raised(db_session, budget, deadline):
    with pytest.raises(ValueError, match="resources"):
        prepare(db_session, budget=budget, deadline=deadline)
    assert db_session.query(Plan).count() == 0


def test_budget_and_handoff_keep_partial_work_and_original_deadline(db_session):
    _, plan, _ = prepare(db_session, budget=1)
    original = plan.execution_json["deadline"]
    result = ex.resume(db_session, plan.id, confirm=True)
    assert result["stop_reason"] == "tool_attempt_budget_exhausted"
    packet = result["specialist"]
    assert packet["outcome"] == "incomplete" and len(packet["evidence"]) == 1
    assert packet["reserved_tool_calls"] == 1 and packet["remaining_tool_calls"] == 0
    assert ex.resume(db_session, plan.id, confirm=True)["specialist"] == packet
    assert plan.execution_json["deadline"] == original
    assert db_session.query(ToolRun).count() == 1


@pytest.mark.parametrize("kind", ["result", "substitution", "revision", "binding", "contract", "source"])
def test_tampering_never_yields_verified_handoff(db_session, monkeypatch, kind):
    skill, plan, _ = prepare(db_session)
    result = ex.resume(db_session, plan.id, confirm=True)
    step = plan.steps[0]
    run = db_session.get(ToolRun, result["steps"][0]["run_id"])
    if kind == "result":
        output = {**run.output_json, "result": "0.300001"}
        output["receipt_sha256"] = ex.digest({k: v for k, v in output.items() if k != "receipt_sha256"})
        run.output_json, run.verified_output_hash = output, ex.digest(output)
        step.execution_json = {**step.execution_json, "output_hash": run.verified_output_hash}
    elif kind == "substitution":
        other = ToolRun(tool_name=run.tool_name, status="completed", input_json=run.input_json,
                        output_json=run.output_json, verified_output_hash=run.verified_output_hash,
                        execution_fingerprint=run.execution_fingerprint)
        db_session.add(other)
        db_session.flush()
        step.execution_json = {**step.execution_json, "result_run": other.id}
    elif kind == "revision":
        step.execution_json = {**step.execution_json, "revision": "0" * 64}
    elif kind == "binding":
        plan.execution_json = {**plan.execution_json, "max_tool_calls": 12}
    elif kind == "source":
        monkeypatch.setattr(specialist, "revision", lambda: "0" * 64)
    else:
        manifest = copy.deepcopy(skill.executable_json)
        manifest["manifest"]["specialist"]["role"] = "coding"
        skill.executable_json = manifest
    db_session.commit()
    try:
        packet = specialist.handoff(db_session, plan.id, confirm=True)
    except ValueError:
        return
    assert packet["outcome"] == "unverified" and packet["evidence"] == []


def test_permissions_rechecked_for_completed_result(db_session):
    _, plan, _ = prepare(db_session)
    ex.resume(db_session, plan.id, confirm=True)
    tool = db_session.query(ToolDefinition).filter_by(tool_name="decimal_calculate").one()
    tool.enabled = False
    db_session.commit()
    assert specialist.handoff(db_session, plan.id, confirm=True)["outcome"] == "unverified"
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "blocked"
    assert db_session.query(ToolRun).count() == 2


def test_cancelled_plan_cannot_replay_success(db_session):
    _, plan, _ = prepare(db_session)
    ex.resume(db_session, plan.id, confirm=True)
    plan.status = "cancelled"
    db_session.commit()
    assert specialist.handoff(db_session, plan.id, confirm=True)["outcome"] != "verified"
    with pytest.raises(ValueError):
        ex.resume(db_session, plan.id, confirm=True)
    assert db_session.query(ToolRun).count() == 2


def test_parent_budget_is_not_reset_by_specialist(db_session):
    _, plan, _ = prepare(db_session)
    with execution_scope(max_calls=3, latency_ms=60000, db=db_session) as parent:
        with model_dispatch("ollama", "synthetic-accounting-only"):
            pass
        before = (parent.max_calls, parent.deadline, copy.deepcopy(parent.attempts), parent.blocked_reason)
        assert ex.resume(db_session, plan.id, confirm=True)["specialist"]["outcome"] == "verified"
        assert current_execution() is parent
        assert before == (parent.max_calls, parent.deadline, parent.attempts, parent.blocked_reason)


def test_expired_parent_prevents_dispatch(db_session):
    _, plan, _ = prepare(db_session)
    with execution_scope(max_calls=3, latency_ms=0):
        result = ex.resume(db_session, plan.id, confirm=True)
    assert result["status"] == "blocked"
    assert result["specialist"]["outcome"] != "verified"
    assert not db_session.query(ToolRun).filter_by(status="completed").first()


def test_minimal_packet_excludes_task_and_receipt_bodies(db_session):
    spec = payload(objective="SYNTHETIC_PRIVATE_OBJECTIVE")
    _, plan, _ = prepare(db_session, spec=spec)
    ex.resume(db_session, plan.id, confirm=True)
    packet = json.dumps(specialist.handoff(db_session, plan.id, confirm=True))
    assert "SYNTHETIC_PRIVATE_OBJECTIVE" not in packet
    assert "0.300000" not in packet and "1.200000" not in packet
    assert "request" not in packet and "system_prompt" not in packet


def test_opt_in_evaluation_lab(db_session):
    for tamper in (False, True):
        status, _ = evaluation_lab._check_specialist_execution(db_session, {"id": str(tamper), "tamper": tamper})
        assert status == "pass"


def test_lab_option_uses_existing_disposable_database(db_session):
    from app.models import EvaluationResult
    run = evaluation_lab.run_evaluation(db_session, include_specialists=True)
    rows = db_session.query(EvaluationResult).filter_by(run_id=run.id).all()
    new = [row for row in rows if row.case_id.startswith("specialist_")]
    assert len(rows) == len(evaluation_lab.load_cases()) + 2
    assert len(new) == 2 and all(row.status == "pass" for row in new)
    assert db_session.query(Plan).count() == 0 and db_session.query(ToolRun).count() == 0


def test_writing_role_reuses_single_step_report_contract(db_session):
    report = {"title": "Synthetic", "narrative": "Unverified supplied text",
              "columns": ["Name"], "rows": [["Synthetic"]]}
    spec = payload(role="writing", output_step="preview", max_tool_calls=1)
    spec.steps = [schemas.SkillStepSpec(key="preview", tool="report_preview",
                                      inputs={"report_json": json.dumps(report)})]
    _, plan, _ = prepare(db_session, spec=spec, budget=1)
    packet = ex.resume(db_session, plan.id, confirm=True)["specialist"]
    assert packet["outcome"] == "verified" and packet["role"] == "writing"
    assert packet["physical_model_calls"] == 0
    assert len(packet["evidence"]) == 1


def test_model_dispatch_is_denied_even_for_misbehaving_l0_handler(db_session, monkeypatch):
    old = registry.TOOLS["decimal_calculate"]
    transported = []

    def handler(db, inputs):
        with model_dispatch("ollama", "synthetic-forbidden"):
            transported.append(True)
        return old.handler(db, inputs)

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(old, handler=handler))
    _, plan, _ = prepare(db_session)
    with execution_scope(max_calls=3, latency_ms=60000) as parent:
        result = ex.resume(db_session, plan.id, confirm=True)
        assert current_execution() is parent and parent.max_calls == 3 and parent.attempts == []
    assert result["status"] == "blocked" and result["specialist"]["outcome"] != "verified"
    assert transported == []


def test_interruption_does_not_create_new_allowance(db_session, monkeypatch):
    old = registry.TOOLS["decimal_calculate"]
    calls = []

    def handler(db, inputs):
        calls.append(True)
        raise KeyboardInterrupt()

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(old, handler=handler))
    _, plan, _ = prepare(db_session)
    deadline = plan.execution_json["deadline"]
    with pytest.raises(KeyboardInterrupt):
        ex.resume(db_session, plan.id, confirm=True)
    db_session.expire_all()
    packet = ex.resume(db_session, plan.id, confirm=True)["specialist"]
    assert packet["outcome"] == "incomplete" and packet["reserved_tool_calls"] == 1
    assert packet["deadline"] == deadline and calls == [True]
    assert db_session.query(ToolRun).count() == 1


def test_api_handoff_uses_existing_authenticated_route(db_session):
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app
    _, plan, _ = prepare(db_session)
    ex.resume(db_session, plan.id, confirm=True)

    def isolated_db():
        yield db_session

    app.dependency_overrides[get_db] = isolated_db
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/intelligence/plans/{plan.id}/specialist-handoff")
            assert response.status_code == 200
            # GET cannot smuggle confirmation or dispatch/replay a tool.
            assert response.json()["outcome"] == "unverified"
            assert response.json()["evidence"] == []
            assert client.get("/api/intelligence/plans/absent/specialist-handoff").status_code == 409
        assert db_session.query(ToolRun).count() == 2
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.auth_boundary
def test_unauthenticated_handoff_denied():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as client:
        assert client.get("/api/intelligence/plans/absent/specialist-handoff").status_code == 401


@pytest.mark.parametrize("window", ["completed", "effect"])
def test_specialist_fresh_process_recovery(tmp_path, window):
    url = "sqlite:///" + (tmp_path / "specialist.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            _, plan, _ = prepare(db, spec=payload(deadline_seconds=120), deadline=120)
            plan_id, deadline = plan.id, plan.execution_json["deadline"]
        source = CHILD.replace("ex.resume(db, sys.argv[2])", "ex.resume(db, sys.argv[2], confirm=True)")
        env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "HF_HUB_OFFLINE": "1"}
        child = subprocess.run([sys.executable, "-c", source, url, plan_id, window],
                               env=env, text=True, capture_output=True, timeout=30)
        assert child.returncode == 23, child.stderr
        resumed = subprocess.run([sys.executable, "-c", source, url, plan_id, "resume"],
                                 env=env, text=True, capture_output=True, timeout=30)
        assert resumed.returncode == 0, resumed.stderr
        result = json.loads(resumed.stdout)
        packet = result["specialist"]
        assert packet["plan_id"] == plan_id and packet["deadline"] == deadline
        assert packet["physical_model_calls"] == 0
        with Session(engine) as db:
            if window == "completed":
                assert packet["outcome"] == "verified" and packet["reserved_tool_calls"] == 2
                assert db.query(ToolRun).count() == 2
            else:
                assert packet["outcome"] == "incomplete" and packet["reserved_tool_calls"] == 1
                assert db.query(ToolRun).count() == 1
                assert result["stop_reason"] == "tool_attempt_budget_exhausted"
    finally:
        engine.dispose()


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("late_clear", [False, True])
@pytest.mark.parametrize("invalid", [None, {}, {"manifest": None}, {"manifest": []},
                                     {"manifest": "synthetic-malformed"}, "synthetic-malformed"])
def test_recovery_contract_denial_preserves_reservations_and_parent(
    db_session, monkeypatch, legacy, late_clear, invalid,
):
    def clear_contract():
        skill.executable_json = copy.deepcopy(invalid)
        db_session.commit()

    if late_clear:
        # Isolate the second read after the existing executor returns; no tool runs.
        def execution_returned(db, plan_id, token, confirm):
            clear_contract()
            return ex.summary(db, plan_id)

        monkeypatch.setattr(ex, "_resume_claimed", execution_returned)

    # Pin the synthetic wrapper before configuration; changing it afterwards
    # correctly triggers the existing source-revision guard before the late read.
    if legacy:
        from tests.test_skill_execution import prepared
        skill, plan, _ = prepared(db_session)
    else:
        skill, plan, _ = prepare(db_session)
    original_state = copy.deepcopy(plan.execution_json)
    original_steps = [copy.deepcopy(step.execution_json) for step in plan.steps]
    status = plan.status
    if not late_clear:
        clear_contract()

    def no_dispatch(*args, **kwargs):
        pytest.fail("Invalid contract must not redispatch a tool")

    monkeypatch.setattr(registry, "run_tool", no_dispatch)
    with execution_scope(max_calls=3, latency_ms=60000, db=db_session) as parent:
        with model_dispatch("ollama", "synthetic-prior-accounting"):
            pass  # Transport accounting only, no model/provider call.
        before = (parent.max_calls, parent.deadline, copy.deepcopy(parent.attempts), parent.blocked_reason)
        with pytest.raises(ValueError, match="Executable skill contract unavailable"):
            ex.resume(db_session, plan.id, confirm=True)
        assert current_execution() is parent
        assert (parent.max_calls, parent.deadline, parent.attempts, parent.blocked_reason) == before
    db_session.expire_all()
    plan = db_session.get(Plan, plan.id)
    assert plan.status == status and plan.execution_json == original_state
    assert [step.execution_json for step in plan.steps] == original_steps
    assert plan.execution_token is None and plan.execution_lease_until is None
    assert db_session.query(ToolRun).count() == 0


@pytest.mark.parametrize("legacy", [False, True])
def test_recovery_contract_api_denial_is_409_without_dispatch(db_session, legacy):
    from fastapi.testclient import TestClient

    from app.db import get_db
    from app.main import app

    if legacy:
        from tests.test_skill_execution import prepared
        skill, plan, _ = prepared(db_session)
    else:
        skill, plan, _ = prepare(db_session)
    original_state = copy.deepcopy(plan.execution_json)
    skill.executable_json = None
    db_session.commit()

    def isolated_db():
        yield db_session

    app.dependency_overrides[get_db] = isolated_db
    try:
        with TestClient(app) as client:
            response = client.post(f"/api/intelligence/plans/{plan.id}/resume", json={"confirm": True})
            assert response.status_code == 409
        db_session.expire_all()
        assert db_session.get(Plan, plan.id).execution_json == original_state
        assert db_session.query(ToolRun).count() == 0
    finally:
        app.dependency_overrides.pop(get_db, None)
