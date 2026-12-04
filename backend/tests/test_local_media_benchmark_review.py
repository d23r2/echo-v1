"""Reviewer synthetic failure-path regressions; no media stack or inference."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "reviewer_benchmark", Path(__file__).resolve().parents[2] / "scripts" / "benchmark_local_media.py"
)
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


@pytest.fixture
def mocked_benchmark(tmp_path, monkeypatch):
    class Image:
        def paste(self, *args):
            pass

        def save(self, buffer, *args):
            buffer.write(b"synthetic")

    class Video:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def add_stream(self, *args, **kwargs):
            return self

        def encode(self, *args):
            return []

        def decode(self, *args, **kwargs):
            return []

    class Thread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def join(self, *args, **kwargs):
            pass

    monkeypatch.setitem(
        sys.modules,
        "PIL",
        SimpleNamespace(
            Image=SimpleNamespace(new=lambda *args: Image()),
            ImageDraw=SimpleNamespace(
                Draw=lambda image: SimpleNamespace(
                    rectangle=lambda *args, **kwargs: None, ellipse=lambda *args, **kwargs: None
                )
            ),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "av",
        SimpleNamespace(
            open=lambda *args: Video(), VideoFrame=SimpleNamespace(from_image=lambda image: image)
        ),
    )
    monkeypatch.setattr(benchmark.threading, "Thread", Thread)
    monkeypatch.setattr(benchmark, "memory_sample", lambda: {"available_mib": 3000, "system_used_mib": 1000})
    (tmp_path / "moondream-provenance.json").write_text(json.dumps({"manifest_sha256": "digest"}))
    (tmp_path / "whisper-provenance.json").write_text(json.dumps({"revision": "synthetic", "files": {}}))

    def request(path, payload=None, timeout=120):
        if path == "tags":
            return {"models": [{"name": "moondream:1.8b", "digest": "digest"}]}
        if path == "ps":
            return {"models": []}
        return {"done": True, "response": "red square and blue circle"}

    monkeypatch.setattr(benchmark, "request", request)
    return tmp_path, request


def test_cleanup_failure_preserves_original_error_and_report(mocked_benchmark, monkeypatch):
    assets, request = mocked_benchmark

    def broken_request(path, payload=None, timeout=120):
        if path == "generate":
            if "prompt" in payload:
                raise RuntimeError("synthetic vision failure")
            raise OSError("synthetic cleanup failure")
        return request(path, payload, timeout)

    monkeypatch.setattr(benchmark, "request", broken_request)
    with pytest.raises(RuntimeError, match="synthetic vision failure"):
        benchmark.main(assets, vision_only=True)
    report = json.loads((assets / "benchmark-generate-results.json").read_text())
    assert report["cleanup_error"] == "OSError"
    assert report["physical_attempts"][0]["outcome"] == "failed_unknown"


@pytest.mark.parametrize("killed", [False, True])
def test_failed_worker_marks_native_receipts_unknown(mocked_benchmark, monkeypatch, killed):
    assets, _ = mocked_benchmark

    class Child:
        returncode = 1
        was_killed = False

        def poll(self):
            return None if killed else 1

        def kill(self):
            self.was_killed = True

        def communicate(self):
            return "", "synthetic failure after native encode"

    child = Child()
    monkeypatch.setattr(benchmark.subprocess, "Popen", lambda *args, **kwargs: child)
    if killed:
        samples = iter([3000, 3000, 767])
        monkeypatch.setattr(
            benchmark, "memory_sample", lambda: {"available_mib": next(samples), "system_used_mib": 1000}
        )
    with pytest.raises(RuntimeError, match="ASR resource/deadline stop" if killed else "ASR worker failed"):
        benchmark.main(assets)
    report = json.loads((assets / "benchmark-generate-results.json").read_text())
    assert child.was_killed is killed
    assert report["accounting_complete"] is False
    assert "unknown" in report["missing_worker_attempts"]
    assert all(event["provider"] != "local_whisper" for event in report["physical_attempts"])
