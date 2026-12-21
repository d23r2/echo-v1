import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.models import Attachment, Message
from app.providers.base import current_execution, model_dispatch
from app.routers import voice_draft
from app.services import local_media, permission_center

ROUTE = "/api/voice-draft"
AAC = b"\x00\x00\x00\x18ftypmp42synthetic"
HEADERS = {"Content-Type": "audio/mp4", "X-Echo-Voice-Confirmed": "1", "X-Echo-Client": "1"}


@pytest.fixture
def draft_app(monkeypatch, db_session):
    monkeypatch.setattr(local_media, "voice_draft_available", lambda: True)
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 4096})
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.auth_boundary
def test_auth_confirmation_and_capability_fail_before_transcription(draft_app, authenticated_api_token, monkeypatch):
    monkeypatch.setattr(local_media, "transcribe_upload", lambda *a, **kw: pytest.fail("transcription started"))
    assert draft_app.post(ROUTE, content=AAC, headers=HEADERS).status_code == 401
    auth = {"Authorization": f"Bearer {authenticated_api_token}", "X-Echo-Client": "1"}
    assert draft_app.post(ROUTE, content=AAC, headers=auth).status_code == 403
    assert draft_app.post(
        ROUTE, content=AAC, headers={**HEADERS, **auth, "X-Echo-Client": "0"}
    ).status_code == 403
    monkeypatch.setattr(local_media, "voice_draft_available", lambda: False)
    assert draft_app.post(ROUTE, content=AAC, headers={**HEADERS, **auth}).status_code == 503


@pytest.mark.parametrize(
    "content, mime, expected",
    [
        (b"private raw bytes", "audio/mp4", 422),
        (AAC, "multipart/form-data", 415),
        (AAC + b"0" * voice_draft.MAX_AUDIO_BYTES, "audio/mp4", 413),
    ],
    ids=["invalid-header", "multipart", "over-limit"],
)
def test_invalid_audio_never_transcribes(draft_app, monkeypatch, content, mime, expected):
    monkeypatch.setattr(local_media, "transcribe_upload", lambda *a, **kw: pytest.fail("transcription started"))
    response = draft_app.post(ROUTE, content=content, headers={**HEADERS, "Content-Type": mime})
    assert response.status_code == expected and "private raw bytes" not in response.text


def test_voice_permission_and_memory_deny_before_work(draft_app, db_session, monkeypatch):
    monkeypatch.setattr(local_media, "transcribe_upload", lambda *a, **kw: pytest.fail("transcription started"))
    permission_center.set_permission_level(db_session, "voice_input", "disabled")
    assert draft_app.post(ROUTE, content=AAC, headers=HEADERS).status_code == 403
    permission_center.set_permission_level(db_session, "voice_input", "ask_first")
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 4095})
    assert draft_app.post(ROUTE, content=AAC, headers=HEADERS).status_code == 422


def test_success_returns_only_draft_and_does_not_write_chat(draft_app, db_session, monkeypatch, tmp_path):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path))

    def transcribe(audio, *, draft_check):
        assert audio == AAC
        assert current_execution().max_calls == 2
        for operation in ("encode", "generate"):
            draft_check()
            with model_dispatch("local_whisper", "tiny.en", operation=operation):
                pass
        return {"text": "editable synthetic draft", "segments": []}

    monkeypatch.setattr(local_media, "transcribe_upload", transcribe)
    response = draft_app.post(ROUTE, content=AAC, headers=HEADERS)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"text": "editable synthetic draft"}
    assert db_session.query(Attachment).count() == db_session.query(Message).count() == 0
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("cause", ["permission", "stop", "session"])
def test_authority_change_prevents_next_dispatch_and_discards_draft(draft_app, db_session, monkeypatch, cause):
    from app.auth import request_session_valid

    attempts = []
    revoked = False

    def transcribe(audio, *, draft_check):
        nonlocal revoked
        with model_dispatch("local_whisper", "tiny.en", operation="encode"):
            attempts.append("encode")
        with Session(db_session.get_bind()) as policy_db:
            if cause == "permission":
                permission_center.set_permission_level(policy_db, "voice_input", "disabled")
            elif cause == "stop":
                permission_center.stop_supported_runs(policy_db)
            else:
                revoked = True
        draft_check()
        pytest.fail("A stopped request advanced to generate")

    monkeypatch.setattr(local_media, "transcribe_upload", transcribe)
    monkeypatch.setattr(voice_draft, "request_session_valid", lambda request: not revoked and request_session_valid(request))
    response = draft_app.post(ROUTE, content=AAC, headers=HEADERS)
    assert response.status_code == {"permission": 403, "stop": 409, "session": 401}[cause]
    assert attempts == ["encode"] and "text" not in response.json()


def test_disconnect_abandons_audio_and_new_confirmation_is_required(
    draft_app, authenticated_api_token, monkeypatch,
):
    from threading import Event
    from time import sleep

    started, disconnected, stopped = Event(), Event(), Event()
    attempts = []

    def transcribe(audio, *, draft_check):
        started.set()
        assert disconnected.wait(timeout=2)
        try:
            for _ in range(200):
                draft_check()
                sleep(0.01)
        except voice_draft.DraftRejected as exc:
            assert exc.status == 499
            stopped.set()
            raise
        pytest.fail("Disconnected request advanced")

    async def run():
        headers = {**HEADERS, "Authorization": f"Bearer {authenticated_api_token}", "Host": "testserver"}
        first = True

        async def receive():
            nonlocal first
            if first:
                first = False
                return {"type": "http.request", "body": AAC, "more_body": False}
            assert await asyncio.to_thread(started.wait, 2)
            disconnected.set()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.start":
                assert message["status"] != 200

        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "method": "POST", "scheme": "http",
            "path": ROUTE, "query_string": b"", "http_version": "1.1",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
        await asyncio.wait_for(app(scope, receive, send), 5)

    monkeypatch.setattr(local_media, "transcribe_upload", transcribe)
    asyncio.run(run())
    assert stopped.is_set()

    def fresh(audio, *, draft_check):
        draft_check()
        attempts.append(audio)
        return {"text": "fresh draft"}

    monkeypatch.setattr(local_media, "transcribe_upload", fresh)
    assert draft_app.post(ROUTE, content=AAC, headers={"Content-Type": "audio/mp4"}).status_code == 403
    assert attempts == []
    assert draft_app.post(ROUTE, content=AAC, headers=HEADERS).json() == {"text": "fresh draft"}
    assert attempts == [AAC]


def test_existing_voice_permission_description_updated_without_widening(db_session):
    setting = permission_center.set_permission_level(db_session, "voice_input", "disabled")
    setting.description = permission_center._LEGACY_VOICE_INPUT_DESCRIPTION
    db_session.commit()

    refreshed = next(row for row in permission_center.list_permissions(db_session) if row.permission_key == "voice_input")
    assert refreshed.level == "disabled"
    assert "choose to transcribe" in refreshed.description
