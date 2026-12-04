"""Opt-in synthetic local-media benchmark. Never provision assets or alter live settings.

Run with the existing backend Python and --assets pointing at approved protected
media-assets. Inference is sequential; results are synthetic acceptance evidence,
not a general accuracy benchmark or physical-device validation.
"""

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.request


class AccountedNative:
    """Reuse the production native-call guard in this opt-in harness."""

    def __new__(cls, native):
        from app.services.local_media import AccountedWhisper

        return AccountedWhisper(native)


def memory_sample():
    # Share the same admission telemetry as the optional production adapter.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.services.local_media import memory_sample as shared_sample

    return shared_sample()


def request(path, payload=None, timeout=120):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/" + path,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    # Local HTTP only, ignore proxy configuration.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
        req, timeout=timeout
    ) as response:
        return json.load(response)


def worker(assets):
    sys.path.insert(0, str(assets / "python"))
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    # ASR takes only a pinned local directory; block accidental network access.
    import socket

    def denied(*_args, **_kwargs):
        raise RuntimeError("Network disabled in local ASR benchmark")

    socket.socket.connect = denied
    from faster_whisper import WhisperModel

    model = WhisperModel(
        str(assets / "whisper-tiny.en"),
        device="cpu",
        compute_type="int8",
        cpu_threads=2,
        num_workers=1,
        local_files_only=True,
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.providers.base import execution_scope

    native = model.model
    model.model = AccountedNative(native)
    # Disjoint benchmark allocation: parent has 3 vision calls, worker 3 native
    # calls, at most 6 total. Not a production shared-context/recovery adapter.
    with execution_scope(max_calls=3, latency_ms=120000) as state:
        segments, info = model.transcribe(
            str(assets / "synthetic-speech.wav"),
            language="en",
            beam_size=1,
            temperature=0.0,
            vad_filter=False,
            word_timestamps=False,
            condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segments)  # consume lazy inference
    result = {
        "text": text,
        "language": info.language,
        "duration_seconds": info.duration,
        "compute_type": native.compute_type,
        "native_attempts": state.attempts,
    }
    if not (assets / "asr-counted-results.json").exists():
        (assets / "asr-counted-results.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
    print(json.dumps(result))


def main(assets, vision_only=False):
    if (assets / "benchmark-generate-results.json").exists():
        raise RuntimeError(
            "Preserve prior benchmark evidence; do not repeat without a fresh approved output directory"
        )
    if os.name != "nt":
        raise RuntimeError(
            "This measured Windows harness requires Windows memory telemetry"
        )
    sys.path.insert(0, str(assets / "python"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.providers.base import execution_scope, model_dispatch
    from PIL import Image, ImageDraw
    import av

    provenance = json.loads(
        (assets / "moondream-provenance.json").read_text(encoding="utf-8")
    )
    digest = provenance["manifest_sha256"]
    tags = request("tags")["models"]
    assert next(m["digest"] for m in tags if m["name"] == "moondream:1.8b") == digest
    if request("ps")["models"]:
        raise RuntimeError(
            "Another local model is loaded; do not disrupt it for this benchmark"
        )
    if memory_sample()["available_mib"] < 2500:
        raise RuntimeError(
            "Need at least 2500MiB available RAM before bounded benchmark"
        )
    models = assets / "whisper-tiny.en"
    wp = json.loads((assets / "whisper-provenance.json").read_text(encoding="utf-8"))
    for name, item in wp["files"].items():
        assert (
            hashlib.sha256((models / name).read_bytes()).hexdigest() == item["sha256"]
        )

    images = []
    for color, shape in [("red", "square"), ("blue", "circle")]:
        image = Image.new("RGB", (384, 256), "white")
        draw = ImageDraw.Draw(image)
        if shape == "square":
            draw.rectangle((100, 40, 284, 224), fill=color)
        else:
            draw.ellipse((100, 40, 284, 224), fill=color)
        images.append(image)
    both = Image.new("RGB", (768, 256), "white")
    both.paste(images[0])
    both.paste(images[1], (384, 0))
    video_path = assets / "synthetic-two-shapes.mp4"
    with av.open(str(video_path), "w") as output:
        stream = output.add_stream("mpeg4", rate=2)
        stream.width = 384
        stream.height = 256
        stream.pix_fmt = "yuv420p"
        for image in [images[0], images[0], images[1], images[1]]:
            for packet in stream.encode(av.VideoFrame.from_image(image)):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
    samples = []
    with av.open(str(video_path)) as video:
        for index, frame in enumerate(video.decode(video=0)):
            if index in (0, 3):
                samples.append((float(frame.time), frame.to_image()))

    stop = threading.Event()
    telemetry = []

    def monitor():
        while not stop.is_set():
            m = memory_sample()
            try:
                result = subprocess.run(
                    [
                        "nvidia-smi",
                        "--query-gpu=memory.used",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    creationflags=0x08000000,
                )
                m["gpu_used_mib"] = int(result.stdout.strip().splitlines()[0])
            except (OSError, ValueError, subprocess.SubprocessError):
                m["gpu_used_mib"] = None
            telemetry.append(m)
            stop.wait(0.5)

    baseline = memory_sample()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    results = []
    asr_accounting_complete = True
    cleanup_error = None

    def vision(image, prompt):
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        with model_dispatch(
            "ollama", "moondream:1.8b", operation="generate"
        ) as remaining:
            data = request(
                "generate",
                {
                    "model": "moondream:1.8b",
                    "stream": False,
                    "prompt": prompt,
                    "images": [base64.b64encode(buffer.getvalue()).decode()],
                    "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 128},
                    "keep_alive": 0,
                },
                timeout=min(120, remaining),
            )
            if data.get("done") is not True:
                raise RuntimeError("Missing terminal vision outcome")
        return {
            "text": data["response"],
            "load_ms": round(data.get("load_duration", 0) / 1e6, 1),
            "total_ms": round(data.get("total_duration", 0) / 1e6, 1),
            "done_reason": data.get("done_reason"),
        }

    try:
        with execution_scope(max_calls=3, latency_ms=240000) as execution:
            started = time.perf_counter()
            r = vision(
                both,
                "What are the colors and shapes of the two objects? Answer briefly.",
            )
            r.update(
                stage="image", elapsed_seconds=round(time.perf_counter() - started, 2)
            )
            r["expected_colors_present"] = all(
                c in r["text"].lower() for c in ("red", "blue")
            )
            results.append(r)
            # keep_alive=0 is requested, but verify unload before native ASR.
            if request("ps")["models"]:
                raise RuntimeError(
                    "Vision model did not unload; refuse overlapping ASR"
                )
            if not vision_only:
                asr_accounting_complete = False
                started = time.perf_counter()
                child = subprocess.Popen(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--assets",
                        str(assets),
                        "--asr-worker",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=0x08000000,
                )
                deadline = min(time.monotonic() + 120, execution.deadline)
                while child.poll() is None:
                    if (
                        time.monotonic() > deadline
                        or memory_sample()["available_mib"] < 768
                    ):
                        child.kill()
                        child.communicate()
                        raise RuntimeError("ASR resource/deadline stop")
                    time.sleep(0.2)
                stdout, stderr = child.communicate()
                if child.returncode:
                    raise RuntimeError("ASR worker failed: " + stderr[-600:])
                r = json.loads(stdout)
                asr_accounting_complete = True
                expected = "the red square is beside the blue circle"
                normalized = " ".join(re.findall(r"[a-z]+", r["text"].lower()))
                r.update(
                    stage="audio",
                    elapsed_seconds=round(time.perf_counter() - started, 2),
                    exact_normalized_match=normalized == expected,
                )
                results.append(r)
            for timestamp, image in samples:
                if request("ps")["models"]:
                    raise RuntimeError("Another model remains loaded")
                started = time.perf_counter()
                r = vision(
                    image, "What is the color and shape of the object? Answer briefly."
                )
                r.update(
                    stage="video_sample",
                    timestamp=timestamp,
                    elapsed_seconds=round(time.perf_counter() - started, 2),
                )
                r["expected_color_present"] = (
                    "red" if timestamp == 0 else "blue"
                ) in r["text"].lower()
                results.append(r)
    finally:
        stop.set()
        thread.join(timeout=4)
        # Unload only the exact benchmark model, never unrelated models.
        try:
            request("generate", {"model": "moondream:1.8b", "keep_alive": 0})
        except Exception as exc:
            cleanup_error = type(exc).__name__
        report = {
            "accounting_complete": asr_accounting_complete,
            "missing_worker_attempts": "none"
            if asr_accounting_complete
            else "unknown; worker failed before receipt",
            "cleanup_error": cleanup_error,
            "model_digest": digest,
            "whisper_revision": wp["revision"],
            "results": results,
            "baseline": baseline,
            "sampled_peak_system_used_mib": max(
                (x["system_used_mib"] for x in telemetry), default=None
            ),
            "sampled_min_available_mib": min(
                (x["available_mib"] for x in telemetry), default=None
            ),
            "sampled_peak_gpu_used_mib": max(
                (x["gpu_used_mib"] for x in telemetry if x["gpu_used_mib"] is not None),
                default=None,
            ),
            "physical_attempts": (
                execution.attempts
                + [
                    event
                    for result in results
                    for event in result.get("native_attempts", [])
                ]
            )
            if "execution" in locals()
            else [],
            "limits": "Synthetic two-colour geometry, one synthetic English utterance, two sampled video frames; not general accuracy/device validation. System RAM includes unrelated processes; GPU sampled, not hard peak. Native ASR encode/generate/language/alignment calls gated separately in worker; worker allocation3 plus parent allocation3. No production recovery integration claimed.",
        }
        if (assets / "benchmark-generate-results.json").exists():
            raise RuntimeError(
                "Preserve prior benchmark evidence; use a fresh approved output directory"
            )
        (assets / "benchmark-generate-results.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--asr-worker", action="store_true")
    parser.add_argument("--vision-only", action="store_true")
    args = parser.parse_args()
    worker(args.assets) if args.asr_worker else main(args.assets, args.vision_only)
