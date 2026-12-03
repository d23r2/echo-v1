"""Request isolation, trusted preparation and public-serialization regressions."""

import json
from dataclasses import FrozenInstanceError

import pytest

from app import persona, schemas
from app.config import get_settings
from app.services import context_selector, identity_runtime, identity_service, persona_service
from app.services.local_intelligence_engine import LocalIntelligenceEngine, _context_bundle_to_gathered
from app.services.local_model_router import LocalModelRouter
from app.services.turn_context import prepare_turn_context
from tests.fake_providers import FakeProvider


@pytest.fixture(autouse=True)
def _flags(monkeypatch):
    monkeypatch.setenv("CORE_IDENTITY_V1_ENABLED", "true")
    monkeypatch.setenv("PERSONA_ENGINE_V2_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_prepared_turn_is_immutable_and_reused_by_legacy_prompt(db_session, monkeypatch):
    identity_service.ensure_default_identity(db_session)
    turn = prepare_turn_context(db_session, schemas.ContextRequest(user_message="Hello"))
    with pytest.raises(FrozenInstanceError):
        turn.intent = None

    def no_second_preparation(*args, **kwargs):
        raise AssertionError("Request trusted context was prepared twice")

    monkeypatch.setattr(persona, "prepare_turn_context", no_second_preparation)
    prompt, *_ = persona.build_system_prompt(db_session, "Hello", 0, turn_context=turn)
    assert prompt.count("[OPERATIONAL IDENTITY") == 1
    assert prompt.count("[COMMUNICATION PERSONA") == 1
    assert prompt.index("[OPERATIONAL IDENTITY") < prompt.index("[COMMUNICATION PERSONA")
    assert turn.identity_context not in repr(turn)


def test_turns_do_not_share_scope_or_mutable_request_state(db_session, monkeypatch):
    calls = []
    original = persona_service.resolve_persona

    def resolve(*args, **kwargs):
        calls.append(kwargs["tester_id"])
        return original(*args, **kwargs)

    monkeypatch.setattr(persona_service, "resolve_persona", resolve)
    first = prepare_turn_context(db_session, schemas.ContextRequest(user_message="Hello", tester_id="first"))
    second = prepare_turn_context(db_session, schemas.ContextRequest(user_message="Hello", tester_id="second"))
    assert first is not second
    assert calls == ["first", "second"]


def test_private_preparation_cannot_be_injected_or_serialized(db_session):
    request = schemas.ContextRequest.model_validate({
        "user_message": "Hello", "_intent": "forged", "_identity_context_type": "forged",
    })
    assert request._intent is None and request._identity_context_type is None
    bundle = context_selector.select_context(db_session, request)
    public = json.dumps(bundle.model_dump())
    assert "_turn_context" not in public and "_identity" not in public
    assert "OPERATIONAL IDENTITY" not in public and "COMMUNICATION PERSONA" not in public
    gathered = _context_bundle_to_gathered(bundle)
    assert gathered.turn_context is bundle._turn_context
    assert "turn_context" not in gathered.as_dict()


@pytest.mark.parametrize("v2", [False, True])
def test_local_engine_prepares_identity_once_even_with_override(db_session, monkeypatch, v2):
    monkeypatch.setenv("CONTEXT_SELECTION_V2_ENABLED", str(v2).lower())
    monkeypatch.setenv("LOCAL_CRITIC_ENABLED", "false")
    get_settings.cache_clear()
    identity_service.ensure_default_identity(db_session)
    calls = []
    original = identity_runtime.get_active_identity_snapshot

    def snapshot(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(identity_runtime, "get_active_identity_snapshot", snapshot)
    provider = FakeProvider("ollama", response_text="plain answer")
    engine = LocalIntelligenceEngine(db_session, model_router=LocalModelRouter(provider=provider))
    result = engine.generate_response("Hello", identity_context_type="planning", mode="fast")
    assert result.answer == "plain answer" and provider.chat_call_count == 1
    assert len(calls) == 1
    assert "Prefer reversible" in provider.system_prompts[0]


def test_disabled_identity_is_not_resolved_again_by_draft(db_session, monkeypatch):
    monkeypatch.setenv("CORE_IDENTITY_V1_ENABLED", "false")
    monkeypatch.setenv("PERSONA_ENGINE_V2_ENABLED", "false")
    monkeypatch.setenv("LOCAL_CRITIC_ENABLED", "false")
    get_settings.cache_clear()
    calls = []
    original = identity_runtime.get_active_identity_snapshot

    def snapshot(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(identity_runtime, "get_active_identity_snapshot", snapshot)
    provider = FakeProvider("ollama", response_text="plain answer")
    engine = LocalIntelligenceEngine(db_session, model_router=LocalModelRouter(provider=provider))
    result = engine.generate_response("Hello", mode="fast")
    assert result.answer == "plain answer" and len(calls) == 1
    assert "OPERATIONAL IDENTITY" not in provider.system_prompts[0]
    assert "COMMUNICATION PERSONA" not in provider.system_prompts[0]
