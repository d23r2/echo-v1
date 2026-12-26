"""Pinned local vision, privacy, sparse scope and shared budgets; no model calls."""

import base64
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image, UnidentifiedImageError

from app.config import get_settings
from app.db import init_db
from app.main import app
from app.providers import ollama_provider as provider
from app.providers.base import DispatchBlocked, current_execution, execution_scope, model_dispatch
from app.services import host_resources, local_media, local_media_worker

init_db()


@pytest.fixture
def transport(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "local_vision_enabled", True)
    monkeypatch.setattr(settings, "ollama_enabled", True)
    calls = []
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 8192})
    monkeypatch.setattr(
        provider.httpx,
        "get",
        lambda *a, **kw: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "models": [{"name": provider.LOCAL_VISION_MODEL, "digest": provider.LOCAL_VISION_DIGEST}]
            },
        ),
    )

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "done": True,
                "done_reason": "stop",
                "message": {"content": "A red square.", "thinking": "synthetic trace must not escape"},
            },
        )

    monkeypatch.setattr(provider.httpx, "post", post)
    return calls


def test_pinned_local_transport_discards_reasoning_and_bounds_request(transport):
    with execution_scope(max_calls=1, cost_budget=0) as state:
        assert provider.OllamaProvider().describe_image(b"synthetic JPEG") == "A red square."
    assert len(transport) == len(state.attempts) == 1
    url, kwargs = transport[0]
    assert url.endswith("/api/chat") and kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
    payload = kwargs["json"]
    assert payload["model"] == provider.LOCAL_VISION_MODEL and payload["think"] is False
    assert (
        payload["keep_alive"] == 0
        and payload["options"]["num_ctx"] == 2048
        and payload["options"]["num_predict"] == 128
    )
    assert base64.b64decode(payload["messages"][0]["images"][0]) == b"synthetic JPEG"


def test_visual_budget_denies_transport(transport):
    with execution_scope(max_calls=0), pytest.raises(DispatchBlocked):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport


def test_visual_recovery_still_rejected(transport):
    with execution_scope() as state:
        state.recovery = object()
        with pytest.raises(DispatchBlocked, match="visual payloads"):
            provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport and not state.attempts


def test_pin_drift_never_sends_image(transport, monkeypatch):
    monkeypatch.setattr(
        provider.httpx,
        "get",
        lambda *a, **kw: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"models": [{"name": provider.LOCAL_VISION_MODEL, "digest": "drift"}]},
        ),
    )
    with pytest.raises(ValueError, match="unavailable"):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport


@pytest.mark.parametrize("field", ["local_vision_enabled", "ollama_enabled"])
def test_disabled_setting_never_sends_image(transport, monkeypatch, field):
    monkeypatch.setattr(get_settings(), field, False)
    assert not provider.local_vision_available()
    with pytest.raises(ValueError):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport


@pytest.mark.parametrize(
    "result",
    [
        {"done": False, "message": {"content": "partial"}},
        {"done": True, "done_reason": "length", "message": {"content": "cut off"}},
        {"done": True, "done_reason": "stop", "message": {"content": ""}},
        {"done": True, "done_reason": "stop", "message": {"content": "<think>synthetic</think>answer"}},
    ],
)
def test_partial_empty_or_trace_content_is_not_visual_success(transport, monkeypatch, result):
    monkeypatch.setattr(
        provider.httpx,
        "post",
        lambda *a, **kw: SimpleNamespace(raise_for_status=lambda: None, json=lambda: result),
    )
    with execution_scope() as state, pytest.raises(ValueError):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert state.attempts[0]["outcome"] == "failed_unknown"


def visual_receipt(monkeypatch, frames=2):
    data = {
        "frames": [
            {"timestamp": float(i), "jpeg": base64.b64encode(b"synthetic JPEG").decode()}
            for i in range(frames)
        ]
    }
    monkeypatch.setattr(
        local_media.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout=json.dumps(data).encode()),
    )


def test_sampled_frames_share_parent_capacity_and_cannot_replay(transport, monkeypatch):
    visual_receipt(monkeypatch)
    with execution_scope(max_calls=1) as state, pytest.raises(DispatchBlocked):
        local_media.describe_upload(b"clip", "video/mp4", authorize=lambda: True)
    assert len(state.attempts) == len(transport) == 1


def test_permission_rechecked_between_visual_frames(transport, monkeypatch):
    visual_receipt(monkeypatch)
    grants = iter([True, True, False])
    with execution_scope(), pytest.raises(PermissionError):
        local_media.describe_upload(b"clip", "video/mp4", authorize=lambda: next(grants))
    assert len(transport) == 1


def test_invalid_frame_receipt_cannot_dispatch(transport, monkeypatch):
    visual_receipt(monkeypatch, frames=3)
    with pytest.raises(local_media.MediaUnavailable):
        local_media.describe_upload(b"clip", "video/mp4", authorize=lambda: True)
    assert not transport


def test_image_decoder_bounds_and_removes_metadata():
    image = Image.new("RGB", (1024, 768), "red")
    source = io.BytesIO()
    image.save(source, "PNG")
    receipt = local_media_worker.decode_visual(source.getvalue(), "image")
    with Image.open(io.BytesIO(base64.b64decode(receipt["frames"][0]["jpeg"]))) as normalized:
        assert normalized.format == "JPEG" and max(normalized.size) <= 512 and not normalized.getexif()
    with pytest.raises(UnidentifiedImageError):
        local_media_worker.decode_visual(b"<svg>synthetic</svg>", "image")


def test_silent_video_no_audio_receipt_is_explicit(monkeypatch):
    monkeypatch.setattr(
        local_media.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b'{"audio_present":false}'),
    )
    assert local_media.decode_audio(b"video", allow_no_audio=True) == (None, 0.0)
    with pytest.raises(local_media.MediaUnavailable):
        local_media.decode_audio(b"video")


def test_video_and_image_statuses_are_not_claimed_without_real_operation(monkeypatch):
    from app.router import ModelRouter
    from app.routers import chat
    from tests.fake_providers import FakeProvider

    monkeypatch.setattr(get_settings(), "local_vision_enabled", True)
    monkeypatch.setattr(get_settings(), "local_media_enabled", False)
    seen = []

    def describe(content, mime_type, *, authorize):
        assert authorize()
        seen.append(current_execution())
        with model_dispatch("ollama", provider.LOCAL_VISION_MODEL, operation="vision"):
            pass
        return {
            "scope": "first_last_frames_only",
            "observations": [{"timestamp": 0.0, "interpretation": "synthetic frame"}],
        }

    monkeypatch.setattr(local_media, "describe_upload", describe)
    monkeypatch.setattr(chat, "model_router", ModelRouter(providers=[FakeProvider("ollama")]))
    client = TestClient(app)
    for mime, status in [("image/png", "vision_analyzed"), ("video/mp4", "video_sampled")]:
        result = client.post(
            "/api/chat/send-with-files",
            data={"analyze_media": "true"},
            files={"files": ("synthetic", io.BytesIO(b"synthetic"), mime)},
        )
        assert result.status_code == 200, result.text
        assert result.json()["message"]["attachments"][0]["analysis_status"] == status
        assert len(seen[-1].attempts) == 2


def test_feature_optin_is_local_only(transport, monkeypatch):
    monkeypatch.setattr("app.routers.features.model_router.statuses", lambda: {})
    response = TestClient(app).get("/api/features")
    assert response.status_code == 200
    assert (
        response.json()["vision"]["available"] is True and response.json()["vision"]["provider"] == "ollama"
    )
    monkeypatch.setattr(get_settings(), "local_vision_enabled", False)
    assert TestClient(app).get("/api/features").json()["vision"]["available"] is False


@pytest.mark.parametrize("available", [0, 4095])
def test_memory_pressure_blocks_before_physical_attempt(transport, monkeypatch, available):
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": available})
    with execution_scope() as state, pytest.raises(local_media.MediaUnavailable, match="4096"):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport and not state.attempts


def test_memory_pressure_preserves_shared_capacity_for_explicit_resumption(transport, monkeypatch):
    grants = iter([4096, 4095, 4096])
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": next(grants)})
    with execution_scope(max_calls=2) as state:
        provider.OllamaProvider().describe_image(b"synthetic")
        with pytest.raises(local_media.MediaUnavailable):
            provider.OllamaProvider().describe_image(b"synthetic")
        assert len(state.attempts) == 1
        provider.OllamaProvider().describe_image(b"synthetic")
    assert len(state.attempts) == len(transport) == 2
    assert all(event["outcome"] == "completed" for event in state.attempts)


def test_unknown_telemetry_fails_closed(transport, monkeypatch):
    def unavailable():
        raise local_media.MediaUnavailable("Local memory telemetry unavailable")

    monkeypatch.setattr(local_media, "memory_sample", unavailable)
    with execution_scope() as state, pytest.raises(local_media.MediaUnavailable):
        provider.OllamaProvider().describe_image(b"synthetic")
    assert not transport and not state.attempts


def test_memory_pressure_prevents_decoder_start(transport, monkeypatch):
    monkeypatch.setattr(local_media, "memory_sample", lambda: {"available_mib": 4095})

    def forbidden(*args, **kwargs):
        pytest.fail("decoder started under denied memory admission")

    monkeypatch.setattr(local_media.subprocess, "run", forbidden)
    with execution_scope() as state, pytest.raises(local_media.MediaUnavailable):
        local_media.describe_upload(b"synthetic", "image/png", authorize=lambda: True)
    assert not transport and not state.attempts


def test_linux_memory_preflight_respects_container_headroom(monkeypatch):
    class File:
        def __init__(self, name):
            self.name = str(name)

        def __truediv__(self, name):
            return File(self.name + "/" + name)

        def is_file(self):
            return self.name.endswith("memory.max")

        def read_text(self):
            return {
                "/proc/meminfo": "MemTotal: 8388608 kB\nMemAvailable: 4194304 kB\n",
                "/sys/fs/cgroup/memory.max": str(3 * 1024**3),
                "/sys/fs/cgroup/memory.current": str(1024**3),
            }[self.name]

    settings = get_settings()
    native_os_name = host_resources.os.name
    host_read = Mock(return_value={"available_bytes": 8 * 1024**3})
    with monkeypatch.context() as patch:
        # Simulate Linux locally; do not change pathlib's global platform.
        patch.setattr(local_media, "os", SimpleNamespace(name="posix"))
        patch.setattr(local_media, "Path", File)
        patch.setattr(settings, "host_resource_required", True)
        patch.setattr(settings, "host_resource_snapshot_path", "/synthetic-host/snapshot.json")
        patch.setattr(settings, "host_resource_publisher_session", "a" * 32)
        patch.setattr(host_resources, "read_host_sample", host_read)
        sample = local_media.memory_sample()
        assert host_resources.os.name == native_os_name
    host_read.assert_called_once_with("/synthetic-host/snapshot.json", "a" * 32)
    assert sample == {
        "available_mib": 2048.0,
        "system_used_mib": 1024.0,
        "guest_available_mib": 2048.0,
        "host_available_mib": 8192.0,
        "memory_scope": "host_and_guest_minimum",
    }
