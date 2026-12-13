"""Real owner HTTP control and persisted boundaries; synthetic work only."""
import copy
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.main import app
from app.models import OrchestrationRun, Plan, ToolRun
from app.providers.base import DispatchBlocked, execution_scope, model_dispatch
from app.services import permission_center as permissions
from app.services import skill_execution as skills
from app.services import tool_registry as registry
from tests.fake_providers import FakeProvider
from tests.test_orchestration_recovery import patch_router, request
from tests.test_skill_composition import prepare

STOP = "/api/intelligence/emergency-stop"


@pytest.fixture
def owner(db_session):
    previous = app.dependency_overrides.copy()
    permissions.ensure_defaults(db_session)
    registry.ensure_registered(db_session)

    def database():
        with Session(db_session.get_bind()) as db:
            yield db

    app.dependency_overrides[get_db] = database
    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_owner_control_cancels_plan_and_blocks_new_work_after_process_recovery(owner, db_session):
    skill, plan = prepare(db_session)
    plan_id = plan.id
    before = copy.deepcopy(plan.execution_json)
    assert owner.get(STOP).json() == {"stopped": False}
    assert owner.post(STOP).json()["plans_cancelled"] == 1
    assert owner.get(STOP).json()["stopped"]
    assert owner.post(f"/api/intelligence/plans/{plan_id}/resume", json={"confirm": True}).status_code == 409
    blocked = registry.run_tool(db_session, "decimal_calculate", {"operation": "add", "left": "1", "right": "2"}, confirm=True)
    assert blocked.status == "blocked" and blocked.output_json is None
    assert db_session.query(ToolRun).count() == 1
    assert owner.post(STOP + "/reset", json={}).status_code == 409
    script = """import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.models import Plan
from app.services.permission_center import run_execution_state
from app.services.skill_execution import resume
engine=create_engine(sys.argv[1])
with Session(engine) as db:
 assert not run_execution_state(db=db)[0]
 assert db.get(Plan,sys.argv[2]).status=='cancelled'
 try: resume(db,sys.argv[2],confirm=True)
 except ValueError: pass
 else: raise AssertionError('Cancelled run resumed')
print('persisted-stop-and-terminal-plan')
"""
    env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "PYTHONDONTWRITEBYTECODE": "1"}
    child = subprocess.run([sys.executable, "-B", "-c", script, str(db_session.get_bind().url), plan_id],
                           env=env, capture_output=True, text=True, timeout=30)
    assert child.returncode == 0, child.stderr
    assert "persisted-stop-and-terminal-plan" in child.stdout
    assert owner.post(STOP + "/reset", json={"confirm": True}).json() == {"stopped": False}
    assert owner.post(f"/api/intelligence/plans/{plan_id}/resume", json={"confirm": True}).status_code == 409
    db_session.expire_all()
    assert db_session.get(Plan, plan_id).execution_json == before
    assert db_session.get(Plan, plan_id).status == "cancelled"
    # Explicit new work can be admitted after reset; old reservation is never renewed.
    new = skills.create_run(db_session, skill.id, schemas.SkillRunRequest(idempotency_key="explicit-new-after-owner-reset", max_tool_calls=2))
    assert new.id != plan_id and new.status == "proposed"


def test_stop_between_producer_and_consumer_prevents_redispatch(owner, db_session, monkeypatch):
    _, plan = prepare(db_session)
    before = copy.deepcopy(plan.execution_json)
    original = skills._complete

    def stop_after_producer(db, step, run, *args, **kwargs):
        original(db, step, run, *args, **kwargs)
        assert owner.post(STOP).status_code == 200

    with monkeypatch.context() as patch:
        patch.setattr(skills, "_complete", stop_after_producer)
        assert owner.post(f"/api/intelligence/plans/{plan.id}/resume", json={"confirm": True}).status_code == 409
    db_session.expire_all()
    stopped = db_session.get(Plan, plan.id)
    assert stopped.status == "cancelled" and db_session.query(ToolRun).count() == 1
    assert {key: stopped.execution_json[key] for key in before} == before
    assert stopped.execution_json["stop_reason"] is None  # Existing activation bookkeeping, not a renewed budget.
    assert sum(len(s.execution_json["runs"]) for s in stopped.steps) == 1


def test_old_context_cannot_revive_after_fast_stop_reset(owner, db_session):
    with execution_scope(db=db_session, max_calls=3) as state:
        deadline = state.deadline
        assert owner.post(STOP).status_code == 200
        assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 200
        with pytest.raises(DispatchBlocked, match="owner_stop_requested"):
            with model_dispatch("ollama", "synthetic"):
                pytest.fail("No transport may be entered")
        assert state.attempts == [] and state.max_calls == 3 and state.deadline == deadline


def test_inflight_synthetic_orchestration_keeps_accounting_and_terminal_stop(owner, db_session, monkeypatch):
    entered, release = Event(), Event()

    def synthetic_response(*args):
        entered.set()
        assert release.wait(10)
        return "synthetic result already admitted"

    fake = FakeProvider("ollama", response_text=synthetic_response)
    patch_router(monkeypatch, fake)
    payload = request(max_model_calls=2)
    from app.services import orchestration_engine as oe

    def worker():
        with Session(db_session.get_bind()) as db:
            return oe.run_orchestration(db, payload).id

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        try:
            assert entered.wait(10)
            with Session(db_session.get_bind()) as db:
                running = db.query(OrchestrationRun).one()
                run_id = running.id
                before = {k: running.recovery_json[k] for k in ("deadline", "max_calls", "binding_hash")}
            stopped = owner.post(STOP)
            assert stopped.status_code == 200 and stopped.json()["orchestrations_cancelled"] == 1
        finally:
            release.set()
        assert future.result(timeout=15) == run_id
    with Session(db_session.get_bind()) as db:
        stopped = db.get(OrchestrationRun, run_id)
        assert stopped.status == "cancelled" and stopped.stop_reason == "owner_stop_requested"
        assert stopped.total_model_calls == len(stopped.recovery_json["attempts"]) == 1
        assert stopped.recovery_json["attempts"][0]["outcome"] == "completed"
        assert {k: stopped.recovery_json[k] for k in before} == before
        assert stopped.execution_token is None and stopped.answer is None
    assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 200
    response = owner.post(f"/api/intelligence/orchestration/runs/{run_id}/resume", json=payload.model_dump())
    assert response.status_code == 409


@pytest.mark.auth_boundary
def test_stop_and_reset_are_owner_authenticated(owner, authenticated_api_token):
    assert owner.get(STOP).status_code == 401
    assert owner.post(STOP).status_code == 403
    assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 403


def test_ordinary_permission_edits_and_defaults_cannot_reopen_owner_stop(owner, db_session):
    _, plan = prepare(db_session)
    assert owner.post(STOP).status_code == 200
    for level in ("allowed", "disabled"):
        response = owner.patch("/api/permissions/run_execution", json={"level": level})
        assert response.status_code == 404
        assert owner.get(STOP).json()["stopped"]
    assert owner.post("/api/permissions/reset-defaults").status_code == 200
    assert owner.get(STOP).json()["stopped"]
    db_session.expire_all()
    assert db_session.get(Plan, plan.id).status == "cancelled"
    assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 200
    assert owner.post(f"/api/intelligence/plans/{plan.id}/resume", json={"confirm": True}).status_code == 409


def test_stop_during_usage_reservation_prevents_transport_and_releases_charge(owner, db_session, monkeypatch):
    from app import usage
    from app.models import ProviderUsageDaily
    original = usage.reserve_request

    def stopped_reservation(*args):
        result = original(*args)
        assert owner.post(STOP).status_code == 200
        return result

    monkeypatch.setattr(usage, "reserve_request", stopped_reservation)
    with execution_scope(db=db_session) as state, pytest.raises(DispatchBlocked, match="owner_stop_requested"):
        with model_dispatch("synthetic-cloud", "synthetic"):
            pytest.fail("Stop acknowledged before transport; no physical attempt permitted")
    assert state.attempts == []
    assert db_session.query(ProviderUsageDaily).filter_by(provider="synthetic-cloud").one().request_count == 0


def test_direct_tool_watchdog_and_nested_scope_retain_stop_after_reset(owner, db_session):
    # Same shared fresh boundary used by native watchdog, no native process opened.
    with registry.l0_execution_scope(db_session) as parent:
        assert registry.authorization_error(db_session, "decimal_calculate", True) is None
        assert owner.post(STOP).status_code == 200
        assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 200
        with registry.l0_execution_scope(db_session):
            assert registry.authorization_error(db_session, "decimal_calculate", True) is not None
        assert parent.max_calls == 0 and parent.attempts == []
        assert registry.authorization_error(db_session, "decimal_calculate", True) is not None
    assert registry.authorization_error(db_session, "decimal_calculate", True) is None
    assert db_session.query(ToolRun).count() == 0


def test_unavailable_stop_storage_denies_without_dispatch(db_session):
    from app.models import PermissionSetting
    PermissionSetting.__table__.drop(db_session.get_bind())
    with execution_scope(db=db_session) as state, pytest.raises(DispatchBlocked, match="owner stop state unavailable"):
        with model_dispatch("ollama", "synthetic"):
            pytest.fail("No fail-open on missing authority storage")
    assert state.attempts == []


def test_stop_after_tool_claim_prevents_handler_entry(owner, db_session, monkeypatch):
    from contextlib import contextmanager
    from dataclasses import replace
    original = registry._tool_execution_scope
    entered = []

    def forbidden_handler(*args):
        entered.append(True)
        pytest.fail("Fresh authority required after durable tool claim")

    @contextmanager
    def stop_before_handler(*args):
        with original(*args):
            assert owner.post(STOP).status_code == 200
            yield

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(
        registry.TOOLS["decimal_calculate"], handler=forbidden_handler))
    monkeypatch.setattr(registry, "_tool_execution_scope", stop_before_handler)
    run = registry.run_tool(db_session, "decimal_calculate", {"operation": "add", "left": "1", "right": "2"}, confirm=True)
    assert run.status == "failed" and run.output_json is None and entered == []


def test_direct_tool_claim_cannot_adopt_reset_revision_before_scope(owner, db_session, monkeypatch):
    from contextlib import contextmanager
    from dataclasses import replace
    original = registry._tool_execution_scope
    entered = []

    def forbidden_handler(*args):
        entered.append(True)
        pytest.fail("A pre-stop claimed tool must not adopt a post-reset scope")

    @contextmanager
    def reset_before_scope(*args):
        assert db_session.query(ToolRun).one().status == "running"
        assert owner.post(STOP).status_code == 200
        assert owner.post(STOP + "/reset", json={"confirm": True}).status_code == 200
        with original(*args):
            yield

    monkeypatch.setitem(registry.TOOLS, "decimal_calculate", replace(
        registry.TOOLS["decimal_calculate"], handler=forbidden_handler))
    monkeypatch.setattr(registry, "_tool_execution_scope", reset_before_scope)
    run = registry.run_tool(db_session, "decimal_calculate", {"operation": "add", "left": "1", "right": "2"}, confirm=True)
    assert run.status == "failed" and run.output_json is None and entered == []


def test_initial_permission_seeding_is_not_an_owner_stop(db_session):
    # Exact v2 integration transition: an execution begins before list_permissions
    # materialises default rows. Exercise real SQL and dispatch, not a gate mock.
    assert permissions.run_execution_state(db=db_session) == (True, "initial")
    with execution_scope(db=db_session) as state:
        permissions.list_permissions(db_session)
        assert permissions.run_execution_state(db=db_session) == (True, "initial")
        with model_dispatch("ollama", "synthetic"):
            pass
    assert len(state.attempts) == 1 and state.attempts[0]["outcome"] == "completed"


@pytest.mark.parametrize("seed_first", [False, True])
def test_real_stop_reset_after_lazy_initialisation_still_fences_old_context(db_session, seed_first):
    with execution_scope(db=db_session) as state:
        if seed_first:
            permissions.list_permissions(db_session)
        permissions.stop_supported_runs(db_session)
        permissions.set_permission_level(db_session, "run_execution", "allowed", _owner_stop=True)
        revision = permissions.run_execution_state(db=db_session)[1]
        assert revision != "initial"
        permissions.list_permissions(db_session)  # Idempotent seeding must not erase a stop epoch.
        assert permissions.run_execution_state(db=db_session)[1] == revision
        with pytest.raises(DispatchBlocked, match="owner_stop_requested"):
            with model_dispatch("ollama", "synthetic"):
                pytest.fail("A real stop/reset must never be classified as default seeding")
        assert state.attempts == []
