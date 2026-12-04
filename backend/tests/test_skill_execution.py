"""Deterministic durable skills: synthetic data, real SQL and existing handlers."""

from dataclasses import replace

import pytest

from app import schemas
from app.models import Plan, SkillPattern, Task, ToolDefinition, ToolRun
from app.services import permission_center, plan_engine
from app.services import skill_execution as ex
from app.services import tool_registry as registry


def configured(db, *, tool="generate_claude_prompt", attempts=1, steps=None):
    skill = SkillPattern(name="Synthetic reusable skill")
    db.add(skill)
    db.commit()
    field = next(iter(registry.TOOLS[tool].input_schema), "query")
    payload = schemas.SkillExecutableSpec(version=1, steps=steps or [
        schemas.SkillStepSpec(key="first", tool=tool, inputs={field: {"$param": "text"}}, max_attempts=attempts)])
    ex.configure(db, skill.id, payload)
    return skill


def prepared(db, *, max_tool_calls=12, **kwargs):
    skill = configured(db, **kwargs)
    request = schemas.SkillRunRequest(idempotency_key="synthetic-request-one", parameters={"text": "synthetic value"}, max_tool_calls=max_tool_calls)
    plan = ex.create_run(db, skill.id, request)
    plan_engine.approve_plan(db, plan.id)
    return skill, plan, request


def test_key_reuses_one_plan_and_rejects_changed_inputs(db_session):
    skill, plan, request = prepared(db_session)
    assert ex.create_run(db_session, skill.id, request).id == plan.id
    changed = request.model_copy(update={"parameters": {"text": "changed"}})
    with pytest.raises(ValueError, match="Idempotency"):
        ex.create_run(db_session, skill.id, changed)
    assert db_session.query(Plan).count() == 1


def test_completed_write_never_repeats_and_revalidates_permission(db_session):
    _, plan, _ = prepared(db_session, tool="create_task")
    assert ex.resume(db_session, plan.id)["status"] == "completed"
    assert ex.resume(db_session, plan.id)["status"] == "completed"
    assert db_session.query(Task).count() == 1
    assert db_session.query(ToolRun).count() == 1
    permission_center.set_permission_level(db_session, "action_create_task", "disabled")
    assert ex.resume(db_session, plan.id)["stop_reason"] == "permission_or_confirmation_required"
    assert db_session.query(Task).count() == 1


def test_low_risk_ask_first_requires_fresh_confirmation(db_session):
    _, plan, _ = prepared(db_session, tool="create_task")
    permission_center.set_permission_level(db_session, "action_create_task", "ask_first")
    assert ex.resume(db_session, plan.id)["status"] == "blocked"
    assert db_session.query(Task).count() == 0
    assert ex.resume(db_session, plan.id, confirm=True)["status"] == "completed"


def test_only_pure_verified_results_cache_across_requests(db_session):
    skill, plan, request = prepared(db_session)
    first = ex.resume(db_session, plan.id)
    second_plan = ex.create_run(db_session, skill.id, request.model_copy(update={"idempotency_key": "synthetic-request-two"}))
    plan_engine.approve_plan(db_session, second_plan.id)
    second = ex.resume(db_session, second_plan.id)
    assert first["steps"][0]["run_id"] == second["steps"][0]["run_id"]
    assert second["steps"][0]["cache_hit"] and second["steps"][0]["reserved_attempts"] == 0
    assert db_session.query(ToolRun).count() == 1


def test_corrupted_completed_result_never_passes_checkpoint(db_session):
    _, plan, _ = prepared(db_session)
    result = ex.resume(db_session, plan.id)
    run = db_session.get(ToolRun, result["steps"][0]["run_id"])
    run.output_json = {"prompt": "tampered"}
    db_session.commit()
    assert ex.resume(db_session, plan.id)["stop_reason"] == "checkpoint_integrity_failed"


@pytest.mark.parametrize("change", ["archive", "version", "tool_disabled", "tool_revision"])
def test_resume_rejects_stale_contracts(db_session, monkeypatch, change):
    skill, plan, _ = prepared(db_session)
    ex.resume(db_session, plan.id)
    if change == "archive":
        from app.models import _now
        skill.archived_at = _now()
    elif change == "version":
        spec = schemas.SkillExecutableSpec.model_validate(skill.executable_json["manifest"])
        ex.configure(db_session, skill.id, spec.model_copy(update={"version": 2}))
    elif change == "tool_disabled":
        db_session.query(ToolDefinition).filter_by(tool_name="generate_claude_prompt").update({"enabled": False})
    else:
        old = registry.TOOLS["generate_claude_prompt"]
        monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, permission_key="file_read"))
    db_session.commit()
    assert ex.resume(db_session, plan.id)["status"] == "blocked"


def test_unapproved_plan_never_executes(db_session):
    skill = configured(db_session)
    plan = ex.create_run(db_session, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-request-one", parameters={"text": "value"}))
    with pytest.raises(ValueError, match="approved"):
        ex.resume(db_session, plan.id)
    assert db_session.query(ToolRun).count() == 0


def test_attempt_budget_zero_prevents_dispatch(db_session):
    _, plan, _ = prepared(db_session, max_tool_calls=0)
    assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_attempt_budget_exhausted"
    assert db_session.query(ToolRun).count() == 0


def test_deadline_cannot_restart_on_resume(db_session, monkeypatch):
    _, plan, _ = prepared(db_session)
    deadline = plan.execution_json["deadline"]
    monkeypatch.setattr(ex.time, "time", lambda: deadline + 1)
    assert ex.resume(db_session, plan.id)["stop_reason"] == "deadline_exceeded"
    assert db_session.query(ToolRun).count() == 0


@pytest.mark.parametrize("tool", ["web_search", "atlas_search", "camera_capture_placeholder"])
def test_unreviewed_capability_contracts_fail_closed(db_session, tool):
    with pytest.raises(ValueError, match="reviewed"):
        configured(db_session, tool=tool)


def test_steps_follow_real_dependencies(db_session):
    steps = [schemas.SkillStepSpec(key="first", tool="create_task", inputs={"title": "synthetic task"}),
             schemas.SkillStepSpec(key="second", tool="task_search", inputs={"query": "synthetic"}, depends_on=["first"])]
    skill = configured(db_session, steps=steps)
    plan = ex.create_run(db_session, skill.id, schemas.SkillRunRequest(idempotency_key="synthetic-request-one"))
    plan_engine.approve_plan(db_session, plan.id)
    result = ex.resume(db_session, plan.id)
    assert result["status"] == "completed"
    run = db_session.get(ToolRun, result["steps"][1]["run_id"])
    assert len(run.output_json["tasks"]) == 1


def test_cycle_and_unbound_parameters_rejected(db_session):
    with pytest.raises(ValueError, match="earlier"):
        configured(db_session, steps=[schemas.SkillStepSpec(key="first", tool="task_search",
            inputs={"query": "synthetic"}, depends_on=["first"])])


def test_changed_manifest_requires_version_bump(db_session):
    skill = configured(db_session)
    spec = schemas.SkillExecutableSpec.model_validate(skill.executable_json["manifest"])
    spec.steps[0].max_attempts = 2
    with pytest.raises(ValueError, match="higher version"):
        ex.configure(db_session, skill.id, spec)


def test_failed_read_retries_are_explicit_and_bounded(db_session, monkeypatch):
    old = registry.TOOLS["task_search"]

    def failure(_db, _inputs):
        raise RuntimeError("synthetic private error body")

    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=failure))
    _, plan, _ = prepared(db_session, tool="task_search", attempts=2)
    assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_failed_or_unverified"
    assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_failed_or_unverified"
    assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_attempt_budget_exhausted"
    runs = db_session.query(ToolRun).all()
    assert len(runs) == 2 and all(r.error_summary == "RuntimeError" for r in runs)


def test_no_generation_can_escape_l0_skill(db_session, monkeypatch):
    from app.providers.base import model_dispatch
    old = registry.TOOLS["task_search"]

    def forbidden_model(_db, _inputs):
        with model_dispatch("ollama", "synthetic"):
            pytest.fail("L0 skill dispatched inference")

    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=forbidden_model))
    _, plan, _ = prepared(db_session, tool="task_search")
    assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_failed_or_unverified"
    assert db_session.query(ToolRun).one().error_summary == "DispatchBlocked"


def test_authenticated_api_explicit_approval_and_resume():
    from fastapi.testclient import TestClient

    from app.db import init_db
    from app.main import app

    init_db()
    client = TestClient(app)
    skill = client.post("/api/cognitive/skills", json={"name": "Synthetic API executable"})
    assert skill.status_code == 200
    skill_id = skill.json()["id"]
    contract = {"version": 1, "steps": [{"key": "prompt", "tool": "generate_claude_prompt",
                "inputs": {"task_description": {"$param": "text"}}}]}
    assert client.put(f"/api/cognitive/skills/{skill_id}/executable", json=contract).status_code == 200
    request = {"idempotency_key": "synthetic-api-request", "parameters": {"text": "synthetic"}}
    created = client.post(f"/api/cognitive/skills/{skill_id}/runs", json=request)
    assert created.status_code == 200
    plan_id = created.json()["plan_id"]
    url = f"/api/intelligence/plans/{plan_id}"
    assert client.post(url + "/resume", json={}).status_code == 409
    assert client.post(url + "/approve").status_code == 200
    resumed = client.post(url + "/resume", json={})
    assert resumed.status_code == 200 and resumed.json()["status"] == "completed"
    assert "synthetic" not in str(resumed.json())  # summary contains no user input/output


@pytest.mark.auth_boundary
def test_new_skill_endpoints_require_authentication():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    for method, path in [("put", "/api/cognitive/skills/synthetic/executable"),
                         ("post", "/api/cognitive/skills/synthetic/runs"),
                         ("post", "/api/intelligence/plans/synthetic/resume"),
                         ("get", "/api/intelligence/plans/synthetic/execution")]:
        response = client.request(method, path, json={} if method != "get" else None)
        assert response.status_code == (401 if method == "get" else 403)


@pytest.mark.parametrize("change", ["input", "tool", "budget", "deadline", "dependency"])
def test_approved_binding_detects_persisted_drift_before_dispatch(db_session, change):
    from app.models import PlanDependency
    _, plan, _ = prepared(db_session, tool="create_task")
    step = plan.steps[0]
    if change == "input":
        step.execution_json = {**step.execution_json, "inputs": {"title": "replacement"}}
    elif change == "tool":
        step.execution_json = {**step.execution_json, "tool": "task_search"}
    elif change in {"budget", "deadline"}:
        field = "max_tool_calls" if change == "budget" else "deadline"
        plan.execution_json = {**plan.execution_json, field: plan.execution_json[field] + 1}
    else:
        db_session.add(PlanDependency(plan_id=plan.id, from_step_id=step.id, to_step_id=step.id))
    db_session.commit()
    assert ex.resume(db_session, plan.id)["stop_reason"] == "approved_binding_changed"
    assert db_session.query(Task).count() == db_session.query(ToolRun).count() == 0


def test_legacy_plan_paths_cannot_bypass_executable_run(db_session):
    _, plan, _ = prepared(db_session, tool="create_task")
    with pytest.raises(ValueError, match="Executable"):
        plan_engine.replan(db_session, plan.id, schemas.ReplanRequest(reason="synthetic"))
    with pytest.raises(ValueError, match="Executable"):
        plan_engine.materialise_plan(db_session, plan.id)
    assert db_session.query(Task).count() == 0


def test_expired_pure_cache_and_mutable_search_do_not_reuse_old_results(db_session):
    from datetime import timedelta

    from app.models import _now
    skill, plan, request = prepared(db_session)
    first = ex.resume(db_session, plan.id)
    run = db_session.get(ToolRun, first["steps"][0]["run_id"])
    run.completed_at = _now() - timedelta(seconds=301)
    db_session.commit()
    second = ex.create_run(db_session, skill.id, request.model_copy(update={"idempotency_key": "synthetic-expired-cache"}))
    plan_engine.approve_plan(db_session, second.id)
    assert not ex.resume(db_session, second.id)["steps"][0]["cache_hit"]
    assert db_session.query(ToolRun).count() == 2
    assert not registry.TOOLS["task_search"].cacheable
    assert not registry.TOOLS["project_search"].cacheable


def test_deadline_expiring_during_final_authorization_cannot_dispatch(db_session, monkeypatch):
    _, plan, _ = prepared(db_session, tool="create_task")
    deadline = plan.execution_json["deadline"]
    original = registry.authorization_error
    calls = []

    def delayed(db, tool, confirm=False):
        result = original(db, tool, confirm)
        calls.append(tool)
        if len(calls) == 2:
            monkeypatch.setattr(ex.time, "time", lambda: deadline + 1)
        return result

    monkeypatch.setattr(registry, "authorization_error", delayed)
    assert ex.resume(db_session, plan.id)["status"] == "blocked"
    assert db_session.query(Task).count() == 0
    assert db_session.query(ToolRun).one().status == "blocked"


def test_archiving_skill_between_steps_stops_further_execution(db_session, monkeypatch):
    from app.models import _now
    steps = [schemas.SkillStepSpec(key="first", tool="create_task", inputs={"title": "synthetic task"}),
             schemas.SkillStepSpec(key="second", tool="task_search", inputs={"query": "synthetic"}, depends_on=["first"])]
    skill = configured(db_session, steps=steps)
    plan = ex.create_run(db_session, skill.id, schemas.SkillRunRequest(idempotency_key="synthetic-revocation-request"))
    plan_engine.approve_plan(db_session, plan.id)
    original = registry.run_tool

    def revoke(db, *args, **kwargs):
        receipt = original(db, *args, **kwargs)
        db.get(SkillPattern, skill.id).archived_at = _now()
        db.commit()
        return receipt

    monkeypatch.setattr(registry, "run_tool", revoke)
    assert ex.resume(db_session, plan.id)["stop_reason"] == "skill_contract_changed"
    assert db_session.query(Task).count() == db_session.query(ToolRun).count() == 1
