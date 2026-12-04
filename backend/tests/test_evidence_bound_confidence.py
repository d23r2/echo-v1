"""Confidence labels depend on evidence, not another model's agreement."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.models import AtlasEntry
from app.services.context_gatherer import GatheredContext
from app.services.local_intelligence_engine import (
    LocalIntelligenceEngine,
    _bound_confidence,
    _initial_confidence,
    _parse_critic_json,
)
from app.services.local_model_router import LocalModelRouter
from tests.fake_providers import FakeProvider


def engine_with_responses(db, responses):
    queued = iter(responses)
    provider = FakeProvider("ollama", response_text=lambda *_: next(queued))
    return LocalIntelligenceEngine(db, LocalModelRouter(provider)), provider


@pytest.mark.parametrize("current,proposed,ceiling,expected", [
    ("low", "high", "low", "low"), ("unverified", "high", "unverified", "unverified"),
    ("medium", "low", "medium", "low"), ("low", "medium", "high", "low"),
    ("medium", "certain", "high", "unverified"),
])
def test_critic_cannot_raise_or_invent_confidence(current, proposed, ceiling, expected):
    assert _bound_confidence(current, proposed, ceiling) == expected


@pytest.mark.parametrize("text", [
    '{"passed":"yes","confidence":"high"}',
    '{"passed":true,"confidence":"certain"}',
    '{"passed":true,"needs_repair":true}',
    '{"passed":true,"missing_sources":"false"}',
])
def test_untrusted_or_contradictory_critic_fields_fail_closed(text):
    assert _parse_critic_json(text) is None


def test_recheck_agreement_does_not_upgrade_repaired_answer(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "local_critic_max_repair_loops", 2)
    engine, provider = engine_with_responses(db_session, [
        "A draft with a mistake.",
        '{"passed":false,"needs_repair":true,"confidence":"low"}',
        "A repaired answer.",
        '{"passed":true,"needs_repair":false,"confidence":"high"}',
    ])
    result = engine.generate_response("Review this code for bugs", mode="deep")
    assert provider.chat_call_count == 4 and result.critic_status == "repaired"
    assert result.confidence in {"low", "unverified"}
    assert result.internal_diagnostics["confidence_ceiling"] in {"low", "unverified"}


def test_current_claim_without_sources_cannot_become_verified_by_critic(db_session):
    engine, provider = engine_with_responses(db_session, [
        "An unsupported current score.", '{"passed":true,"confidence":"high"}',
    ])
    result = engine.generate_response("What is the live Liverpool score now?", mode="deep")
    assert provider.chat_call_count == 2 and result.confidence == "unverified"


def test_memory_presence_is_not_the_same_as_verified_evidence():
    intent = SimpleNamespace(intent="memory_lookup", freshness_need="stable", source_need="memory")
    narrative = SimpleNamespace(epistemic_status="Narrative", verification_status="unverified",
                                confidence=0.99, status="active", outdated=False)
    context = GatheredContext(memory_context=["unverified narrative"], atlas_citations=[narrative])
    assert _initial_confidence(intent, context) == "medium"
    narrative.epistemic_status = "Verified"
    narrative.verification_status = "verified"
    assert _initial_confidence(intent, context) == "high"
    narrative.outdated = True
    assert _initial_confidence(intent, context) == "medium"


def test_a_different_provider_is_not_additional_evidence(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "cloud_fallback_enabled", True)
    monkeypatch.setattr(get_settings(), "cloud_fallback_require_user_confirmation", False)
    # Pure function stub; no provider or transport is invoked by this test.
    engine, _provider = engine_with_responses(db_session, ["local draft", '{"passed":true,"confidence":"high"}'])
    monkeypatch.setattr(engine, "_cloud_fallback", lambda *_: ("different model answer", "gemini"))
    result = engine.generate_response("Review this code for bugs", allow_cloud_fallback=True, mode="deep")
    assert result.fallback_used and result.provider == "gemini"
    assert result.confidence in {"low", "unverified"}


@pytest.mark.parametrize("change", ["expires_at", "valid_until", "pending_review", "contradiction", "mixed"])
def test_stale_or_disputed_memory_cannot_authorize_high_confidence(change):
    intent = SimpleNamespace(intent="memory_lookup", freshness_need="stable", source_need="memory")
    entry = SimpleNamespace(epistemic_status="Verified", verification_status="verified",
                            confidence=0.9, status="active", outdated=False)
    context = GatheredContext(memory_context=["stored claim"], atlas_citations=[entry])
    if change in {"expires_at", "valid_until"}:
        setattr(entry, change, datetime.now(UTC) - timedelta(days=1))
    elif change == "pending_review":
        entry.review_state = "pending_review"
    elif change == "contradiction":
        entry.contradiction_group_id = "synthetic-conflict"
    else:
        context.atlas_citations.append(SimpleNamespace(epistemic_status="Narrative"))
    assert _initial_confidence(intent, context) == "medium"


def test_real_atlas_dispute_field_blocks_high_confidence():
    entry = AtlasEntry(content="synthetic claim", epistemic_status="Verified",
                       verification_status="verified", confidence=0.9,
                       status="active", outdated=False, review_state="none")
    intent = SimpleNamespace(intent="memory_lookup", freshness_need="stable", source_need="memory")
    context = GatheredContext(memory_context=[entry.content], atlas_citations=[entry])
    assert _initial_confidence(intent, context) == "high"
    entry.contradiction_group_id = "synthetic-conflict"
    assert _initial_confidence(intent, context) == "medium"
