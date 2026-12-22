"""Physical transport accounting and atomic budgets; no paid/model requests."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from app import schemas
from app.models import ProviderUsageDaily
from app.providers.base import (
    ChatMessage,
    DispatchBlocked,
    ExecutionState,
    execution_scope,
    execution_stream,
    model_dispatch,
    observe_embedding_function,
)
from app.services.local_model_router import LocalModelRouter
from app.services.orchestration_engine import run_orchestration
from app.usage import reserve_request
from tests.fake_providers import FakeProvider


def test_every_retry_consumes_capacity_and_cannot_dispatch_after_cap(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "ollama_model_fast", "missing-role")
    calls = []
    class Provider(FakeProvider):
        def chat(self, system_prompt, messages, model=None):
            with model_dispatch("ollama", model):
                calls.append(model)
                if len(calls) == 1:
                    raise RuntimeError("synthetic unavailable")
                from app.providers.base import split_reasoning_and_answer
                return split_reasoning_and_answer("fallback answer")

    with execution_scope(max_calls=1) as state:
        result = LocalModelRouter(Provider("ollama")).call("fast", "system", [ChatMessage("user", "question")])
    assert len(calls) == len(state.attempts) == 1
    assert state.attempts[0]["outcome"] == "failed_unknown"
    assert not result.ok and result.outcome == "stopped_budget"


def test_atomic_shared_call_budget_under_concurrency():
    state = ExecutionState(max_calls=1)
    def attempt(_):
        try:
            with execution_scope(state=state), model_dispatch("ollama", "synthetic"):
                return True
        except DispatchBlocked:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(20)))
    assert sum(results) == len(state.attempts) == 1


@pytest.mark.parametrize("options", [{"max_calls": 0}, {"latency_ms": 0}, {"token_budget": 0}, {"token_budget": 100}])
def test_hard_pre_dispatch_denials_do_no_work(options):
    sent = []
    with execution_scope(**options) as state, pytest.raises(DispatchBlocked):
        with model_dispatch("ollama", "synthetic"):
            sent.append(True)
    assert not sent and not state.attempts


def test_unknown_cloud_cost_is_not_treated_as_zero():
    with execution_scope(cost_budget=0) as state, pytest.raises(DispatchBlocked, match="cost_budget"):
        with model_dispatch("synthetic-cloud", "unknown-billing"):
            pytest.fail("No dispatch allowed with unknown cost")
    assert not state.attempts


def test_nested_execution_cannot_increase_parent_budget():
    with execution_scope(max_calls=1) as outer:
        with model_dispatch("ollama", "synthetic"):
            pass
        with execution_scope(max_calls=6) as inner, pytest.raises(DispatchBlocked):
            assert inner is outer
            with model_dispatch("ollama", "synthetic"):
                pytest.fail("Nested scope raised a limit")


def test_expired_queue_budget_does_not_call_provider(monkeypatch):
    provider = FakeProvider("ollama")
    with execution_scope(latency_ms=0):
        result = LocalModelRouter(provider).call("fast", "system", [])
    assert provider.chat_call_count == 0 and result.outcome == "stopped_budget"


def test_stream_is_one_dispatch_and_cancel_does_not_claim_completion():
    state = ExecutionState()
    def generate():
        with model_dispatch("ollama", "synthetic", operation="stream"):
            yield "first"
            yield "second"
    stream = execution_stream(state, generate())
    assert next(stream) == "first"
    assert len(state.attempts) == 1 and state.attempts[0]["outcome"] == "dispatched"
    stream.close()
    assert len(state.attempts) == 1 and state.attempts[0]["outcome"] == "cancelled_unknown"


def test_atomic_existing_daily_ledger_cannot_overshoot(db_session):
    bind = db_session.get_bind()
    with ThreadPoolExecutor(max_workers=8) as pool:
        allowed = list(pool.map(lambda _: reserve_request(bind, "azure", 3), range(20)))
    assert sum(bool(value) for value in allowed) == 3
    row = db_session.query(ProviderUsageDaily).filter_by(provider="azure").one()
    assert row.request_count == 3


def test_deadline_expiring_during_atomic_sql_reservation_prevents_transport(db_session, monkeypatch):
    from types import SimpleNamespace

    from app import usage
    from app.providers import base

    now = 100.0
    reserved_date = None
    monkeypatch.setattr(base, "time", SimpleNamespace(monotonic=lambda: now))
    original = usage.reserve_request

    def expire_after_reservation(*args):
        nonlocal now, reserved_date
        reserved_date = original(*args)
        assert reserved_date is not None
        # Let the real SQL reservation commit before moving the dispatch clock.
        now = state.deadline
        return reserved_date

    monkeypatch.setattr(usage, "reserve_request", expire_after_reservation)
    with execution_scope(db=db_session, latency_ms=10) as state, pytest.raises(
        DispatchBlocked, match="^latency_budget_ms exceeded$"
    ):
        with model_dispatch("synthetic-cloud", "synthetic"):
            pytest.fail("Deadline expired in reservation; transport must not start")
    assert not state.attempts
    assert reserved_date is not None
    row = db_session.query(ProviderUsageDaily).filter_by(provider="synthetic-cloud").one()
    assert row.date_key == reserved_date
    assert row.request_count == 0


def test_reservation_storage_failure_fails_closed(db_session, monkeypatch):
    from app import usage
    def failure(*_):
        raise RuntimeError("private database detail")
    monkeypatch.setattr(usage, "reserve_request", failure)
    with execution_scope(db=db_session) as state, pytest.raises(DispatchBlocked, match="usage reservation unavailable"):
        with model_dispatch("synthetic-cloud", "synthetic"):
            pytest.fail("Storage failure must prevent transport")
    assert not state.attempts


def test_embedding_work_is_observed_without_spending_generation_capacity():
    class Embedding:
        @staticmethod
        def name():
            return "synthetic-embedding"
        def get_config(self):
            return {"model": "synthetic"}
        def __call__(self, input):
            return [[float(len(text))] for text in input]
    function = observe_embedding_function(Embedding)
    with execution_scope(max_calls=0) as state:
        assert function(["synthetic", "batch"]) == [[9.0], [5.0]]
    assert len(state.embeddings) == 1 and not state.attempts
    assert function.name() == Embedding.name() and function.get_config() == Embedding().get_config()


def test_failed_engine_message_is_not_a_successful_run(db_session, monkeypatch):
    from app.services import orchestration_engine as engine
    class Unavailable:
        def available(self):
            return False, "synthetic offline"
    monkeypatch.setattr(engine, "LocalModelRouter", lambda: LocalModelRouter(Unavailable()))
    run = run_orchestration(db_session, schemas.OrchestrationRequest(user_message="Hello"))
    assert run.status == "failed" and run.total_model_calls == 0


def test_zero_request_limit_is_respected(db_session):
    run = run_orchestration(db_session, schemas.OrchestrationRequest(user_message="Hello", max_model_calls=0))
    assert run.status == "stopped_budget" and run.total_model_calls == 0


@pytest.mark.parametrize("field", ["token_budget", "max_model_calls", "latency_budget_ms", "cost_budget"])
def test_invalid_budget_rejected(field):
    with pytest.raises(ValueError):
        schemas.OrchestrationRequest(user_message="Hello", **{field: -1})


def test_quota_refund_is_bound_to_original_reservation_date(db_session, monkeypatch):
    from app import usage
    day = ["2026-12-03"]
    monkeypatch.setattr(usage, "_date_key", lambda _: day[0])
    bind = db_session.get_bind()
    old_reservation = usage.reserve_request(bind, "azure", 1)
    day[0] = "2026-12-04"
    assert usage.reserve_request(bind, "azure", 1) == day[0]
    usage.release_request(bind, "azure", old_reservation)
    assert usage.reserve_request(bind, "azure", 1) is None
    assert {r.date_key: r.request_count for r in db_session.query(ProviderUsageDaily)} == {
        "2026-12-03": 0, "2026-12-04": 1}


def test_final_authorization_check_cannot_outlast_dispatch_deadline(db_session, monkeypatch):
    from app.services import permission_center
    calls = []
    state = ExecutionState(bind=db_session.get_bind())
    def permission_check(*_args, **_kwargs):
        calls.append(True)
        if len(calls) == 2:
            state.deadline = time.monotonic() - 1
        return "public", [ChatMessage("user", "approved")]
    monkeypatch.setattr(permission_center, "cloud_payload", permission_check)
    with execution_scope(state=state), pytest.raises(DispatchBlocked):
        with model_dispatch("synthetic-cloud", "synthetic", cloud_text="approved"):
            pytest.fail("Permission query consumed deadline; no transport allowed")
    assert not state.attempts
    assert db_session.query(ProviderUsageDaily).one().request_count == 0


def test_truncated_native_stream_is_not_a_completed_dispatch(monkeypatch):
    import httpx

    from app.providers.ollama_provider import OllamaProvider
    class Response:
        def raise_for_status(self):
            pass
        def iter_lines(self):
            yield json.dumps({"message": {"content": "partial"}, "done": False})
    @contextmanager
    def stream(*_args, **kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        yield Response()
    monkeypatch.setattr(httpx, "stream", stream)
    with execution_scope() as state:
        iterator = OllamaProvider().stream_chat("private", [])
        assert next(iterator) == "partial"
        with pytest.raises(RuntimeError, match="terminal marker"):
            next(iterator)
    assert len(state.attempts) == 1 and state.attempts[0]["outcome"] == "failed_unknown"


def test_fallback_error_does_not_log_private_provider_body(monkeypatch, caplog):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "ollama_model_fast", "synthetic-missing")
    provider = FakeProvider("ollama", raises=RuntimeError("PRIVATE_INPUT_CANARY"))
    result = LocalModelRouter(provider).call("fast", "system", [])
    assert not result.ok and provider.chat_call_count == 2
    assert "PRIVATE_INPUT_CANARY" not in caplog.text


def test_partial_native_stream_has_no_sse_success_or_private_error_log(monkeypatch, caplog):
    import httpx
    from fastapi.testclient import TestClient

    from app.main import app
    from app.providers.ollama_provider import OllamaProvider
    from app.router import ModelRouter
    from app.routers import chat
    provider = OllamaProvider()
    monkeypatch.setattr(provider, "available", lambda: (True, None))
    monkeypatch.setattr(chat, "model_router", ModelRouter([provider]))
    class Response:
        def raise_for_status(self):
            pass
        def iter_lines(self):
            yield json.dumps({"message": {"content": "REASONING: synthetic\nANSWER: " + "partial " * 20}, "done": False})
            raise RuntimeError("PRIVATE_STREAM_CANARY")
    @contextmanager
    def stream(*_args, **_kwargs):
        yield Response()
    monkeypatch.setattr(httpx, "stream", stream)
    with TestClient(app) as client:
        response = client.post("/api/chat/stream", json={"message": "Hello", "provider": "ollama"})
    assert "event: token" in response.text and "event: error" in response.text
    assert "event: done" not in response.text
    assert "PRIVATE_STREAM_CANARY" not in response.text + caplog.text


def test_late_response_cannot_escape_as_completed():
    with execution_scope() as state, pytest.raises(DispatchBlocked):
        with model_dispatch("ollama", "synthetic"):
            state.deadline = time.monotonic() - 1
    assert len(state.attempts) == 1 and state.attempts[0]["outcome"] == "completed_late"


def test_late_empty_terminal_chunk_cannot_complete_native_stream(monkeypatch):
    import httpx

    from app.providers.ollama_provider import OllamaProvider
    with execution_scope() as state:
        class Response:
            def raise_for_status(self):
                pass
            def iter_lines(self):
                yield json.dumps({"message": {"content": "partial"}, "done": False})
                state.deadline = time.monotonic() - 1
                yield json.dumps({"done": True})
        @contextmanager
        def stream(*_args, **_kwargs):
            yield Response()
        monkeypatch.setattr(httpx, "stream", stream)
        iterator = OllamaProvider().stream_chat("system", [])
        assert next(iterator) == "partial"
        with pytest.raises(DispatchBlocked):
            next(iterator)
    assert state.attempts[0]["outcome"] != "completed"
