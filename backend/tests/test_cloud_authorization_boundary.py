"""Privacy boundary tests. No provider credentials or external requests."""

import dataclasses
import time
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.providers.anthropic_provider import AnthropicProvider
from app.providers.azure_openai_provider import AzureOpenAIProvider
from app.providers.base import ChatMessage
from app.providers.gemini_provider import GeminiProvider, generate_image
from app.providers.grok_provider import GrokProvider
from app.providers.openai_provider import OpenAIProvider
from app.services import permission_center as permissions


@pytest.fixture
def consent(db_session, monkeypatch):
    monkeypatch.setattr(get_settings(), "cloud_fallback_enabled", True)
    monkeypatch.setattr(get_settings(), "local_only_auto_routing", False)
    permissions.set_permission_level(db_session, "cloud_api_use", "ask_first")
    return permissions.disclosure_for(db_session, "Explain the public experiment",
        confirmed=True, providers=["openai", "gemini"], privacy_level="cloud_ok")


@pytest.mark.parametrize("provider", [AnthropicProvider, AzureOpenAIProvider, GeminiProvider, GrokProvider, OpenAIProvider])
def test_direct_cloud_provider_cannot_bypass_authorization(provider):
    with pytest.raises(permissions.CloudAuthorizationError):
        provider().chat("private local prompt", [ChatMessage("user", "private history")])


def test_image_transport_cannot_bypass_boundary():
    with pytest.raises(permissions.CloudAuthorizationError):
        generate_image("private image prompt")


def test_payload_is_constructed_from_only_exact_approved_owner_text(consent):
    with permissions.disclosure_scope(consent):
        system, messages = permissions.cloud_payload("openai", "PRIVATE_LOCAL_PERSONA",
            [ChatMessage("assistant", "PRIVATE_ATLAS_HISTORY"), ChatMessage("user", "PRIVATE_FILE_TEXT")])
    assert "PRIVATE" not in system
    assert len(messages) == 1 and messages[0].content == "Explain the public experiment"
    assert messages[0].images is None
    assert "Explain the public experiment" not in repr(consent)


@pytest.mark.parametrize("change", ["permission", "provider", "expiry", "local_only", "disabled", "operation"])
def test_every_dispatch_revalidates_policy(db_session, monkeypatch, consent, change):
    if change == "permission":
        permissions.set_permission_level(db_session, "cloud_api_use", "disabled")
    elif change == "expiry":
        consent = dataclasses.replace(consent, expires=time.monotonic() - 1)
    elif change == "local_only":
        monkeypatch.setattr(get_settings(), "local_only_auto_routing", True)
    elif change == "disabled":
        monkeypatch.setattr(get_settings(), "cloud_fallback_enabled", False)
    elif change == "operation":
        consent = dataclasses.replace(consent, operation="image")
    with permissions.disclosure_scope(consent), pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("grok" if change == "provider" else "openai")


def test_uploads_and_secret_text_never_pass_approved_text_scope(consent):
    with permissions.disclosure_scope(consent), pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("gemini", _local_messages=[ChatMessage("user", "upload", [("image/png", b"synthetic")])])
    secret = dataclasses.replace(consent, user_text="password: synthetic")
    with permissions.disclosure_scope(secret), pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("openai")


def test_missing_confirmation_and_local_privacy_cannot_mint_consent(db_session):
    assert permissions.disclosure_for(db_session, "public request", providers=["openai"], privacy_level="cloud_ok") is None
    assert permissions.disclosure_for(db_session, "public request", confirmed=True, providers=["openai"]) is None


def test_stream_context_is_scoped_per_advance_and_cancellation(consent):
    def stream():
        for _ in range(2):
            yield permissions.cloud_payload("openai")[1][0].content
    iterator = permissions.scoped_stream(consent, stream())
    assert next(iterator) == "Explain the public experiment"
    with pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("openai")
    iterator.close()
    with pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("openai")


def test_nested_consent_cannot_leak_between_requests(consent):
    with permissions.disclosure_scope(consent):
        with permissions.disclosure_scope(None), pytest.raises(permissions.CloudAuthorizationError):
            permissions.cloud_payload("openai")
        assert permissions.cloud_payload("openai")[1][0].content == consent.user_text
    with pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("openai")


def test_actual_sdk_receives_safe_payload_only(consent, monkeypatch):
    import openai

    captured = []
    class Client:
        def __init__(self, **kwargs):
            assert kwargs["max_retries"] == 0
            assert kwargs["http_client"].follow_redirects is False
            kwargs["http_client"].close()
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            captured.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="synthetic answer"))])

    monkeypatch.setattr(openai, "OpenAI", Client)
    with permissions.disclosure_scope(consent):
        result = OpenAIProvider().chat("PRIVATE_PERSONA", [ChatMessage("assistant", "PRIVATE_MEMORY")])
    assert result.text == "synthetic answer"
    assert len(captured) == 1
    assert all("PRIVATE" not in m["content"] for m in captured[0]["messages"])
    assert captured[0]["messages"][-1]["content"] == consent.user_text


@pytest.mark.parametrize("url", ["https://example.invalid", "http://192.168.1.22:11434", "http://secret@localhost:11434"])
def test_local_provider_label_does_not_authorize_remote_disclosure(monkeypatch, url):
    from app.providers.ollama_provider import OllamaProvider

    monkeypatch.setattr(get_settings(), "ollama_base_url", url)
    with pytest.raises(permissions.CloudAuthorizationError):
        OllamaProvider().chat("PRIVATE_CONTEXT", [ChatMessage("user", "private request")])


def test_provider_error_body_is_not_exposed(monkeypatch):
    import httpx

    from app.providers.gemini_provider import _post_sanitized

    response = httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED", "message": "PRIVATE_INPUT_CANARY"}},
                              request=httpx.Request("POST", "https://example.invalid"))
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: response)
    with pytest.raises(RuntimeError) as error:
        _post_sanitized("https://example.invalid", params={}, json={}, timeout=1)
    assert "PRIVATE_INPUT_CANARY" not in str(error.value)
    assert "quota exceeded" in str(error.value)


def test_consent_expiring_during_permission_read_is_rejected(consent, monkeypatch):
    clock = [consent.expires - 1]
    monkeypatch.setattr(permissions, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    original = permissions.check
    def delayed(*args):
        decision = original(*args)
        clock[0] = consent.expires + 1
        return decision
    monkeypatch.setattr(permissions, "check", delayed)
    with permissions.disclosure_scope(consent), pytest.raises(permissions.CloudAuthorizationError):
        permissions.cloud_payload("openai")
