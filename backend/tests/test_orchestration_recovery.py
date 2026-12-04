"""Durable model recovery uses real orchestration, mocked transports and isolated SQL."""

import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import schemas
from app.db import Base
from app.models import OrchestrationRun
from app.services import orchestration_engine as oe
from app.services.local_model_router import LocalModelRouter
from tests.fake_providers import FakeProvider


class Interruption(BaseException):
    pass


def request(**kwargs):
    return schemas.OrchestrationRequest(user_message="I appreciate your patience and kindness.",
        idempotency_key="synthetic-durable-request", **kwargs)


def patch_router(monkeypatch, fake):
    monkeypatch.setattr(oe, "LocalModelRouter", lambda *a, **k: LocalModelRouter(fake))
    monkeypatch.setattr("app.services.local_intelligence_engine.LocalModelRouter", lambda *a, **k: LocalModelRouter(fake))


def interrupted_receipt(db, monkeypatch, payload):
    fake = FakeProvider("ollama", response_text="synthetic answer")
    patch_router(monkeypatch, fake)
    original = oe._ModelRecovery.store

    def crash(self, *args):
        original(self, *args)
        raise Interruption()

    with monkeypatch.context() as patch:
        patch.setattr(oe._ModelRecovery, "store", crash)
        with pytest.raises(Interruption):
            oe.run_orchestration(db, payload)
    run = db.query(OrchestrationRun).one()
    assert run.status == "interrupted" and run.total_model_calls == 1
    return fake, run


def test_completed_model_receipt_replays_even_when_budget_spent(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    result = oe.run_orchestration(db_session, payload, recovery_run_id=run.id)
    assert result.status == "completed" and result.answer == "synthetic answer"
    assert fake.chat_call_count == result.total_model_calls == 1
    assert result.recovery_json["replayed_calls"] == 1
    assert db_session.query(OrchestrationRun).count() == 1
    again = oe.run_orchestration(db_session, payload)
    assert again.id == result.id and fake.chat_call_count == 1


def test_request_and_budget_drift_rejected(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    _, run = interrupted_receipt(db_session, monkeypatch, payload)
    with pytest.raises(ValueError, match="request"):
        oe.run_orchestration(db_session, payload.model_copy(update={"user_message": "changed"}))
    run.recovery_json = {**run.recovery_json, "max_calls": 6}
    db_session.commit()
    with pytest.raises(ValueError, match="binding"):
        oe.run_orchestration(db_session, payload)


def test_corrupt_model_receipt_never_replays(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    data = json.loads(json.dumps(run.recovery_json))
    data["calls"]["0"]["result"]["text"] = "tampered"
    run.recovery_json = data
    db_session.commit()
    result = oe.run_orchestration(db_session, payload)
    assert result.status != "completed" and fake.chat_call_count == 1


def test_corrupted_observed_embedding_count_cannot_be_claimed_on_resume(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    run.recovery_json = {**run.recovery_json, "embedding_operations": 999}
    db_session.commit()
    with pytest.raises(ValueError, match="journal"):
        oe.run_orchestration(db_session, payload)
    assert fake.chat_call_count == 1


def test_role_receipt_provenance_indices_are_integrity_bound(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    data = json.loads(json.dumps(run.recovery_json))
    data["calls"]["0"]["attempts"] = [1, 1]
    run.recovery_json = data
    db_session.commit()
    assert oe.run_orchestration(db_session, payload).status == "stopped_budget"
    assert fake.chat_call_count == 1


def test_absolute_deadline_does_not_renew(db_session, monkeypatch):
    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    deadline = run.recovery_json["deadline"]
    monkeypatch.setattr(oe.time, "time", lambda: deadline + 1)
    result = oe.run_orchestration(db_session, payload)
    assert result.status != "completed" and fake.chat_call_count == 1
    assert result.recovery_json["deadline"] == deadline


@pytest.mark.parametrize("cloud", [{"privacy_level": "cloud_ok"}, {"cloud_confirmed": True}, {"cloud_allowed": True}])
def test_cloud_consent_cannot_be_replayed(db_session, cloud):
    with pytest.raises(ValueError, match="local-only"):
        oe.run_orchestration(db_session, request(**cloud))
    assert db_session.query(OrchestrationRun).count() == 0


def test_changed_routing_contract_blocks_replay(db_session, monkeypatch):
    from app.config import get_settings
    payload = request(max_model_calls=1)
    fake, _ = interrupted_receipt(db_session, monkeypatch, payload)
    monkeypatch.setattr(get_settings(), "ollama_num_ctx", 1024)
    with pytest.raises(ValueError, match="configuration"):
        oe.run_orchestration(db_session, payload)
    assert fake.chat_call_count == 1


def test_checkpoint_storage_failure_prevents_transport(db_session, monkeypatch):
    from app.providers.base import DispatchBlocked
    fake = FakeProvider("ollama")
    patch_router(monkeypatch, fake)
    original = oe._ModelRecovery.persist

    def fail_at_dispatch(self, execution):
        if execution.attempts:
            raise DispatchBlocked("synthetic unavailable storage")
        return original(self, execution)

    monkeypatch.setattr(oe._ModelRecovery, "persist", fail_at_dispatch)
    result = oe.run_orchestration(db_session, request(max_model_calls=1))
    assert result.status == "stopped_budget" and result.total_model_calls == 0
    assert fake.chat_call_count == 0


def test_staged_pipeline_recovers_draft_and_executes_real_critic_stage(db_session, monkeypatch):
    payload = schemas.OrchestrationRequest(user_message="Fix the failing backend test for the login flow",
        task_type="debugging", idempotency_key="synthetic-staged-recovery", max_model_calls=6)
    fake = FakeProvider("ollama", response_text=lambda system, messages:
        '{"passed":true,"needs_repair":false,"confidence":"low"}'
        if messages[-1].content == "Evaluate the draft." else "def add(a, b): return a + b")
    patch_router(monkeypatch, fake)
    original = oe._ModelRecovery.store

    def crash_after_draft(self, ticket, result, execution):
        original(self, ticket, result, execution)
        raise Interruption()

    with monkeypatch.context() as patch:
        patch.setattr(oe._ModelRecovery, "store", crash_after_draft)
        with pytest.raises(Interruption):
            oe.run_orchestration(db_session, payload)
    assert fake.chat_call_count == 1
    result = oe.run_orchestration(db_session, payload)
    assert result.status == "completed" and result.answer, result.stop_reason
    assert result.stage_profile_used == "deep"
    assert fake.chat_call_count == result.total_model_calls == 2
    assert result.recovery_json["replayed_calls"] == 1
    assert [e["stage"] for e in result.recovery_json["attempts"]] == ["draft", "critic"]


def test_recovery_journal_persists_before_dispatch_and_stale_owner_is_fenced(db_session, monkeypatch):
    from app.providers.base import DispatchBlocked, ExecutionState
    from app.services.skill_execution import _claim

    payload = request(max_model_calls=1)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    _claim(db_session, run.id, "current-worker", model=OrchestrationRun)
    stale = oe._ModelRecovery(db_session.get_bind(), run.id, "old-worker")
    with pytest.raises(DispatchBlocked, match="ownership"):
        stale.persist(ExecutionState(attempts=[]))
    assert fake.chat_call_count == 1
    db_session.expire_all()
    assert len(db_session.get(OrchestrationRun, run.id).recovery_json["attempts"]) == 1


def test_supported_long_local_call_retains_lease_and_completed_receipt(db_session, monkeypatch):
    import app.services.skill_execution as skills
    original_now = skills._now

    def slow_response(*_):
        monkeypatch.setattr(skills, "_now", lambda: original_now() + timedelta(seconds=61))
        return "synthetic long-call answer"

    fake = FakeProvider("ollama", response_text=slow_response)
    patch_router(monkeypatch, fake)
    result = oe.run_orchestration(db_session, request(max_model_calls=1, latency_budget_ms=120000))
    assert result.status == "completed" and result.total_model_calls == fake.chat_call_count == 1
    assert len(result.recovery_json["calls"]) == 1


@pytest.mark.parametrize("field,value", [("total_model_calls", 999), ("cloud_used", True), ("tools_used_json", ["synthetic"])])
def test_terminal_replay_cannot_report_fabricated_counts_or_actions(db_session, monkeypatch, field, value):
    fake = FakeProvider("ollama")
    patch_router(monkeypatch, fake)
    payload = request(max_model_calls=1)
    result = oe.run_orchestration(db_session, payload)
    setattr(result, field, value)
    db_session.commit()
    with pytest.raises(ValueError, match="Terminal"):
        oe.run_orchestration(db_session, payload)
    assert fake.chat_call_count == 1


def test_cached_role_cannot_ignore_changed_context_or_repeat_transport(db_session, monkeypatch):
    payload = request(max_model_calls=2)
    fake, run = interrupted_receipt(db_session, monkeypatch, payload)
    # Change only the newly prepared system context; keep owner request identical.
    original = oe.prepare_turn_context

    def changed(*args, **kwargs):
        from types import SimpleNamespace
        turn = original(*args, **kwargs)
        return SimpleNamespace(identity_context="synthetic changed context",
            persona_context=turn.persona_context, resolved_persona=turn.resolved_persona)

    monkeypatch.setattr(oe, "prepare_turn_context", changed)
    result = oe.run_orchestration(db_session, payload, recovery_run_id=run.id)
    assert result.status == "stopped_budget" and "context changed" in result.stop_reason
    assert fake.chat_call_count == 1


def test_checkpoint_excludes_prompts_and_separate_reasoning_fields(db_session, monkeypatch):
    from app.providers.base import ChatResult
    fake = FakeProvider("ollama", chat_result=ChatResult(
        text="synthetic answer", reasoning="synthetic separate private reasoning", memory_json="synthetic private memory"))
    patch_router(monkeypatch, fake)
    result = oe.run_orchestration(db_session, request(max_model_calls=1))
    stored = json.dumps(result.recovery_json)
    assert "synthetic answer" in stored
    assert "private reasoning" not in stored and "private memory" not in stored
    assert "patience and kindness" not in stored and "patience and kindness" not in result.objective


def test_recovery_api_requires_exact_original_request():
    from fastapi.testclient import TestClient

    from app.db import init_db
    from app.main import app

    init_db()
    client = TestClient(app)
    body = request(max_model_calls=0).model_dump()
    created = client.post("/api/intelligence/orchestration/run", json=body)
    assert created.status_code == 200 and created.json()["status"] == "stopped_budget"
    path = f'/api/intelligence/orchestration/runs/{created.json()["id"]}/resume'
    changed = {**body, "max_model_calls": 1}
    assert client.post(path, json=changed).status_code == 409
    resumed = client.post(path, json=body)
    assert resumed.status_code == 200 and resumed.json()["total_model_calls"] == 0


@pytest.mark.auth_boundary
def test_resume_api_rejects_unauthenticated_mutation():
    from fastapi.testclient import TestClient

    from app.main import app

    response = TestClient(app).post("/api/intelligence/orchestration/runs/synthetic/resume", json=request().model_dump())
    assert response.status_code == 403


def test_explicit_retry_after_cancellation_preserves_consumed_slots(db_session, monkeypatch):
    fake = FakeProvider("ollama", response_text=lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    patch_router(monkeypatch, fake)
    policy = oe.get_policy(db_session, "debugging")
    oe.update_policy(db_session, policy.id, schemas.OrchestrationPolicyUpdate(stage_profile="simple", max_model_calls=2))
    payload = request(max_model_calls=2, task_type="debugging")
    assert oe.build_plan(db_session, payload).budgets["max_model_calls"] == 2
    with pytest.raises(KeyboardInterrupt):
        oe.run_orchestration(db_session, payload)
    run = db_session.query(OrchestrationRun).one()
    assert run.status == "interrupted" and run.total_model_calls == 1
    assert run.recovery_json["attempts"][0]["outcome"] == "failed_unknown"
    fake._response_text = "synthetic resumed result"
    resumed = oe.run_orchestration(db_session, payload)
    assert resumed.status == "completed" and fake.chat_call_count == resumed.total_model_calls == 2, resumed.stop_reason


def test_partial_streams_cannot_be_misrepresented_as_completed_replay(db_session):
    with pytest.raises(ValueError, match="non-streaming"):
        oe.run_orchestration(db_session, request(streaming_required=True))
    assert db_session.query(OrchestrationRun).count() == 0


CHILD = r'''
import json, os, sys
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app import schemas
from app.services import orchestration_engine as oe
from app.services.local_model_router import LocalModelRouter
from tests.fake_providers import FakeProvider
fake = FakeProvider("ollama", response_text="synthetic restart answer")
oe.LocalModelRouter = lambda *a, **k: LocalModelRouter(fake)
mode = sys.argv[2]
original = oe._ModelRecovery.store
def crash(self, *args):
    original(self, *args)
    os._exit(23)
if mode == "crash":
    oe._ModelRecovery.store = crash
if mode == "unknown":
    fake._response_text = lambda *_: os._exit(24)
with Session(create_engine(sys.argv[1])) as db:
    result = oe.run_orchestration(db, schemas.OrchestrationRequest(
        user_message="I appreciate your patience and kindness.",
        idempotency_key="synthetic-process-recovery", max_model_calls=1))
    print(json.dumps({"status":result.status,"calls":result.total_model_calls,
        "new_transports":fake.chat_call_count,"answer":result.answer,
        "outcomes":[e["outcome"] for e in result.recovery_json["attempts"]],
        "count_kind":result.model_call_count_kind,"unknown":result.model_calls_unknown}), flush=True)
'''


@pytest.mark.parametrize("mode", ["crash", "unknown"])
def test_real_process_exit_and_budget_survive_restart(tmp_path, mode):
    url = "sqlite:///" + (tmp_path / "models.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    env = {**os.environ, "DATABASE_URL": url, "CLOUD_FALLBACK_ENABLED": "false",
           "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    first = subprocess.run([sys.executable, "-c", CHILD, url, mode], env=env, text=True, capture_output=True, timeout=40)
    assert first.returncode == (23 if mode == "crash" else 24), first.stderr
    with Session(engine) as db:
        run = db.query(OrchestrationRun).one()
        assert len(run.recovery_json["attempts"]) == 1
        assert run.execution_token is not None and run.execution_lease_until is not None
    resumed = subprocess.run([sys.executable, "-c", CHILD, url, "resume"], env=env, text=True, capture_output=True, timeout=40)
    assert resumed.returncode == 0, resumed.stderr
    result = json.loads(resumed.stdout)
    assert result["calls"] == 1 and result["new_transports"] == 0
    if mode == "crash":
        assert result["status"] == "completed" and result["answer"] == "synthetic restart answer"
    else:
        assert result["status"] == "stopped_budget" and result["outcomes"] == ["interrupted_unknown"]
        assert result["count_kind"] == "reservations_including_unknown" and result["unknown"] == 1
    engine.dispose()
