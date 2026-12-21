from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app import attachments
from app.config import get_settings
from app.db import SessionLocal, init_db
from app.main import app
from app.models import Attachment, Conversation, Message
from app.routers import chat

pytestmark = pytest.mark.auth_boundary
UPLOAD = "/api/chat/send-with-files"


@pytest.fixture
def upload_session(tmp_path, monkeypatch, authenticated_api_token):
    init_db()
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path))

    def unexpected(*args, **kwargs):
        pytest.fail("Save only entered inference, analysis or retrieval")

    monkeypatch.setattr(chat, "_prepare_turn_context", unexpected)
    monkeypatch.setattr(chat.model_router, "chat", unexpected)
    monkeypatch.setattr(chat.conversation_search, "index_message", unexpected)
    monkeypatch.setattr(attachments, "extract_text_for_prompt", unexpected)
    from app.services import local_media

    monkeypatch.setattr(local_media, "describe_upload", unexpected)
    return TestClient(app, raise_server_exceptions=False), {
        "Authorization": f"Bearer {authenticated_api_token}",
        "X-Echo-Client": "1",
        "X-Tester-Id": str(uuid4()),
    }, tmp_path


def jpeg(color="blue"):
    stream = BytesIO()
    Image.new("RGB", (8, 8), color).save(stream, format="JPEG")
    return stream.getvalue()


def post(client, headers, request_id, content, **extra):
    return client.post(UPLOAD, headers=headers, data={"save_only_id": request_id, **extra},
                       files={"files": ("synthetic.jpg", content, "image/jpeg")})


def conversations(tester_id):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Conversation).where(Conversation.tester_id == tester_id))


def test_save_only_commits_exact_bytes_and_recovers_one_receipt(upload_session):
    client, headers, directory = upload_session
    key = str(uuid4())
    payload = jpeg()
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(post, client, headers, key, payload) for _ in range(2)]
        first, second = [result.result() for result in pending]
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    saved = first.json()["message"]
    assert saved["role"] == "user" and saved["provider"] is None
    assert saved["attachments"][0]["analysis_status"] == "stored"
    target = first.json()["conversation_id"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == target)) == 1
        attachment = db.scalar(select(Attachment).where(Attachment.message_id == saved["id"]))
        stored = Path(attachment.storage_path)
    assert list(directory.iterdir()) == [stored] and stored.read_bytes() == payload
    assert post(client, headers, key, jpeg("red")).status_code == 409
    stored.write_bytes(b"tampered")
    assert post(client, headers, key, payload).status_code == 409
    assert list(directory.iterdir()) == [stored]


def test_save_only_preserves_auth_scope_and_limits(upload_session, monkeypatch):
    client, headers, directory = upload_session
    key = str(uuid4())
    payload = jpeg()
    assert post(client, {"X-Echo-Client": "1"}, key, payload).status_code == 401
    without_client = {k: v for k, v in headers.items() if k != "X-Echo-Client"}
    assert post(client, without_client, key, payload).status_code == 403
    with SessionLocal() as db:
        foreign = Conversation(tester_id="unrelated-synthetic-tester")
        db.add(foreign)
        db.commit()
        conversation_id = foreign.id
    assert post(client, headers, key, payload, conversation_id=conversation_id).status_code == 404
    assert post(client, headers, key, payload, provider="gemini").status_code == 403
    assert post(client, headers, key, payload, analyze_media="true").status_code == 400
    monkeypatch.setattr(get_settings(), "max_attachment_bytes", len(payload) - 1)
    assert post(client, headers, key, payload).status_code == 413
    assert not list(directory.iterdir()) and conversations(headers["X-Tester-Id"]) == 0


def test_save_only_rolls_back_and_retries_after_storage_error(upload_session, monkeypatch):
    client, headers, directory = upload_session
    key = str(uuid4())
    data = {"save_only_id": key}
    payload = jpeg()
    files = [("files", (name, payload, "image/jpeg")) for name in ("first.jpg", "second.jpg")]
    save = attachments.save_to_disk

    def fail_second(filename, content, **kwargs):
        if filename == "second.jpg":
            raise OSError("synthetic failure")
        return save(filename, content, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(attachments, "save_to_disk", fail_second)
        assert client.post(UPLOAD, headers=headers, data=data, files=files).status_code == 503
    assert list(directory.iterdir()) == [] and conversations(headers["X-Tester-Id"]) == 0
    result = client.post(UPLOAD, headers=headers, data=data, files=files)
    assert result.status_code == 200
    assert [item["filename"] for item in result.json()["message"]["attachments"]] == ["first.jpg", "second.jpg"]
    assert conversations(headers["X-Tester-Id"]) == 1 and len(list(directory.iterdir())) == 2


def test_save_only_replays_after_uncommitted_metadata(upload_session, monkeypatch):
    client, headers, directory = upload_session
    key, payload = str(uuid4()), jpeg()

    def unavailable():
        with SessionLocal() as db:
            def fail_commit():
                raise OSError("synthetic connection failure before commit")

            monkeypatch.setattr(db, "commit", fail_commit)
            yield db

    app.dependency_overrides[chat.get_db] = unavailable
    try:
        assert post(client, headers, key, payload).status_code == 500
    finally:
        app.dependency_overrides.pop(chat.get_db)
    written = list(directory.iterdir())
    assert len(written) == 1 and conversations(headers["X-Tester-Id"]) == 0
    result = post(client, headers, key, payload)
    assert result.status_code == 200 and result.json()["message"]["attachments"][0]["analysis_status"] == "stored"
    assert list(directory.iterdir()) == written and written[0].read_bytes() == payload
