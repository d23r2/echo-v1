"""Bounded native adapter/upload contract; no optional assets or model calls."""

import base64
import hashlib
import io
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import init_db
from app.main import app
from app.providers.base import DispatchBlocked, current_execution, execution_scope, model_dispatch
from app.services import local_media

init_db()


@pytest.fixture
def native_adapter(tmp_path, monkeypatch):
    path = tmp_path / "model.bin"
    path.write_bytes(b"synthetic")
    monkeypatch.setattr(
        local_media, "_MODEL_FILES", {"model.bin": (9, hashlib.sha256(b"synthetic").hexdigest())}
    )
    monkeypatch.setattr(get_settings(), "local_media_enabled", True)
    monkeypatch.setattr(get_settings(), "local_whisper_dir", str(tmp_path))
    monkeypatch.setattr(local_media, "decode_audio", lambda _: (b"\x00\x10" * 16000, 1.0))
    calls = []

    class Native:
        def encode(self):
            calls.append("encode")

        def generate(self):
            calls.append("generate")

    class Model:
        def __init__(self, *args, **kwargs):
            assert kwargs["local_files_only"] and kwargs["device"] == "cpu"
            self.model = Native()

        def transcribe(self, audio, **kwargs):
            assert kwargs["temperature"] == 0 and not kwargs["vad_filter"] and not kwargs["word_timestamps"]

            def segments():
                self.model.encode()
                self.model.generate()
                yield SimpleNamespace(start=0.0, end=1.0, text=" synthetic words ", tokens=[1, 2])

            return segments(), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Model))
    return calls


def test_lazy_transcription_and_reply_share_atomic_budget(native_adapter):
    with execution_scope(max_calls=2, cost_budget=0) as state:
        result = local_media.transcribe_upload(b"synthetic upload")
        with pytest.raises(DispatchBlocked):
            with model_dispatch("ollama", "reply"):
                pytest.fail("Must not exceed parent budget")
    assert result["text"] == "synthetic words"
    assert native_adapter == ["encode", "generate"]
    assert [x["operation"] for x in state.attempts] == ["encode", "generate"]


def test_native_retry_cannot_cross_budget(native_adapter):
    with execution_scope(max_calls=1) as state, pytest.raises(DispatchBlocked):
        local_media.transcribe_upload(b"synthetic")
    assert native_adapter == ["encode"] and len(state.attempts) == 1


def test_silence_does_not_invent_transcript_or_infer(native_adapter, monkeypatch):
    monkeypatch.setattr(local_media, "decode_audio", lambda _: (b"\0\0" * 16000, 1.0))
    with execution_scope() as state:
        result = local_media.transcribe_upload(b"synthetic")
    assert result["silence"] and result["text"] == "" and not state.attempts


def test_disabled_adapter_does_not_decode(monkeypatch):
    monkeypatch.setattr(get_settings(), "local_media_enabled", False)
    monkeypatch.setattr(local_media, "decode_audio", lambda _: pytest.fail("No decoding"))
    with pytest.raises(local_media.MediaUnavailable, match="not enabled"):
        local_media.transcribe_upload(b"synthetic")


def test_asset_tamper_fails_before_decode(native_adapter, monkeypatch):
    monkeypatch.setattr(local_media, "_MODEL_FILES", {"model.bin": (9, "wrong")})
    with pytest.raises(local_media.MediaUnavailable, match="unavailable"):
        local_media.transcribe_upload(b"synthetic")
    assert not native_adapter


@pytest.mark.parametrize("content", [b"", b"x" * (15 * 1024**2 + 1)], ids=["empty", "oversized"])
def test_decode_byte_limits_prevent_subprocess(content, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("No subprocess"))
    with pytest.raises(local_media.MediaUnavailable):
        local_media.decode_audio(content)


def test_decoder_timeout_returns_safe_failure(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("synthetic", 15)

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(local_media.MediaUnavailable, match="local decoding limits"):
        local_media.decode_audio(b"malformed")


@pytest.mark.parametrize(
    "receipt",
    [
        {"pcm_s16": "bad", "sample_rate": 16000},
        {"pcm_s16": base64.b64encode(b"x").decode(), "sample_rate": 16000},
        {"pcm_s16": base64.b64encode(b"xx").decode(), "sample_rate": 48000},
    ],
)
def test_invalid_decoder_receipt_fails_closed(receipt, monkeypatch):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=json.dumps(receipt).encode())
    )
    with pytest.raises(local_media.MediaUnavailable):
        local_media.decode_audio(b"synthetic")


def test_unsupported_native_recovery_is_still_rejected(native_adapter):
    with execution_scope() as state:
        state.recovery = object()
        with pytest.raises(DispatchBlocked, match="Durable recovery only"):
            local_media.transcribe_upload(b"synthetic")
    assert not native_adapter and not state.attempts


def test_transcription_flag_is_explicit_and_permission_gated(monkeypatch):
    from app.routers import chat

    monkeypatch.setattr(get_settings(), "local_media_enabled", True)
    monkeypatch.setattr(chat.permission_center, "check", lambda *args: SimpleNamespace(allowed=False))
    monkeypatch.setattr(local_media, "transcribe_upload", lambda _: pytest.fail("Denied"))
    response = TestClient(app).post(
        "/api/chat/send-with-files",
        data={"analyze_media": "true"},
        files={"files": ("synthetic.wav", io.BytesIO(b"synthetic"), "audio/wav")},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "mime,status", [("audio/wav", "audio_transcribed"), ("video/mp4", "video_audio_transcribed")]
)
def test_confirmed_upload_uses_same_local_context_and_honest_status(monkeypatch, mime, status):
    from app.router import ModelRouter
    from app.routers import chat
    from tests.fake_providers import FakeProvider

    monkeypatch.setattr(get_settings(), "local_media_enabled", True)
    states = []

    def transcribe(_, **kwargs):
        states.append(current_execution())
        with model_dispatch("local_whisper", "tiny.en", operation="encode"):
            pass
        with model_dispatch("local_whisper", "tiny.en", operation="generate"):
            pass
        return {"text": "synthetic transcript", "segments": [], "duration_seconds": 1.0}

    class Local(FakeProvider):
        def chat(self, system, messages, model=None):
            assert current_execution() is states[0]
            assert "synthetic transcript" in messages[-1].content
            assert not any(m.images for m in messages)
            return super().chat(system, messages, model)

    monkeypatch.setattr(local_media, "transcribe_upload", transcribe)
    monkeypatch.setattr(chat, "model_router", ModelRouter(providers=[Local("ollama")]))
    response = TestClient(app).post(
        "/api/chat/send-with-files",
        data={"analyze_media": "true", "provider": "ollama"},
        files={"files": ("synthetic.media", io.BytesIO(b"synthetic"), mime)},
    )
    assert response.status_code == 200, response.text
    assert response.json()["message"]["attachments"][0]["analysis_status"] == status
    assert len(states[0].attempts) == 3
