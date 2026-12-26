"""Opt-in local transcription of explicit uploads. No downloads/cloud/replay."""

import base64
import gc
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
from importlib.util import find_spec
from pathlib import Path

from app.config import get_settings
from app.providers.base import DispatchBlocked, check_execution_deadline, model_dispatch

_MODEL_FILES = {
    "model.bin": (75537502, "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a"),
    "config.json": (2317, "14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5"),
    "tokenizer.json": (2128466, "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"),
    "vocabulary.txt": (422309, "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"),
}
_SLOT = threading.BoundedSemaphore(1)
_PDF_TIMEOUT_SECONDS = 5


class MediaUnavailable(ValueError):
    pass


def memory_sample():
    """Available physical memory, shared with the existing local benchmark.

    Linux also respects a finite cgroup-v2 ceiling; these are admission snapshots,
    not reservations or a hard memory sandbox for inference.
    """
    import ctypes

    if os.name != "nt":
        try:
            info = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, value = line.split(":", 1)
                if key in {"MemAvailable", "MemTotal"}:
                    info[key] = int(value.split()[0]) * 1024
            available, total = info["MemAvailable"], info["MemTotal"]
            group = Path("/sys/fs/cgroup")
            if (group / "memory.max").is_file():
                maximum = (group / "memory.max").read_text().strip()
                if maximum != "max":
                    cap = int(maximum)
                    available = min(available, max(0, cap - int((group / "memory.current").read_text())))
                    total = min(total, cap)
            from app.services.host_resources import apply_host_boundary

            return apply_host_boundary({
                "system_used_mib": round((total - available) / 1048576, 1),
                "available_mib": round(available / 1048576, 1),
            })
        except (OSError, KeyError, ValueError):
            raise MediaUnavailable("Local memory telemetry unavailable") from None

    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong)
            for n in (
                "total",
                "available",
                "page_total",
                "page_available",
                "virtual_total",
                "virtual_available",
                "extended",
            )
        ]

    m = Memory()
    m.length = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise MediaUnavailable("Local memory telemetry unavailable")
    return {
        "system_used_mib": round((m.total - m.available) / 1048576, 1),
        "available_mib": round(m.available / 1048576, 1),
    }


def require_media_memory(label):
    """Deny before native work without queuing or resetting budgets."""
    if memory_sample()["available_mib"] < 4096:
        raise MediaUnavailable(f"{label} needs at least 4096 MiB available RAM; free memory and retry explicitly")


def require_vision_memory():
    require_media_memory("Local vision")


def extract_pdf_text(content, *, max_chars=4000):
    """Bounded L0 text extraction; no retained payload, OCR, replay or model call."""
    import time

    from sqlalchemy.orm import Session

    from app.db import engine
    from app.providers.base import current_execution
    from app.services import permission_center

    if not content or len(content) > 15 * 1024**2 or type(max_chars) is not int or not 1 <= max_chars <= 4000:
        return None
    state = current_execution()
    if state is not None and state.recovery is not None:
        raise DispatchBlocked("Durable recovery does not support PDF payloads")
    bind = state.bind if state is not None and state.bind is not None else engine
    epoch = None

    def guard():
        nonlocal epoch
        check_execution_deadline()
        if state is not None:
            state.check_owner_stop()
        try:
            with Session(bind) as policy:
                allowed, revision = permission_center.run_execution_state(db=policy)
                readable = permission_center.check(policy, "file_read").allowed
        except Exception:
            raise DispatchBlocked("PDF authority unavailable") from None
        if not allowed or (epoch is not None and epoch != revision):
            raise DispatchBlocked("PDF extraction stopped by owner")
        epoch = revision
        if not readable:
            raise PermissionError("File reading is disabled")
        require_media_memory("PDF extraction")
        check_execution_deadline()

    guard()
    if not _SLOT.acquire(blocking=False):
        raise MediaUnavailable("Local media analysis is busy")
    process = None
    readers = []
    output = []
    oversized = threading.Event()
    deadline = time.monotonic() + _PDF_TIMEOUT_SECONDS
    if state is not None:
        deadline = min(deadline, state.deadline)
    try:
        guard()
        if time.monotonic() >= deadline:
            raise MediaUnavailable("PDF extraction exceeded local limits")
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("local_media_worker.py")), "pdf", str(max_chars)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=0x08000000 if sys.platform == "win32" else 0,
            env={**{key: value for key, value in os.environ.items() if key.upper() in {
                "SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE",
                "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "HOME", "LANG", "LC_ALL",
            }}, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
        )

        def send():
            try:
                process.stdin.write(content)
                process.stdin.close()
            except (BrokenPipeError, OSError):
                pass

        def receive():
            try:
                value = process.stdout.read(32769)
                if len(value) > 32768:
                    oversized.set()
                output.append(value)
            except OSError:
                oversized.set()

        readers = [threading.Thread(target=send, daemon=True), threading.Thread(target=receive, daemon=True)]
        for thread in readers:
            thread.start()
        while True:
            guard()
            remaining = deadline - time.monotonic()
            if remaining <= 0 or oversized.is_set():
                raise MediaUnavailable("PDF extraction exceeded local limits")
            try:
                process.wait(timeout=min(0.1, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
        for thread in readers:
            thread.join(timeout=1)
        guard()
        if time.monotonic() >= deadline or any(t.is_alive() for t in readers):
            raise MediaUnavailable("PDF extraction exceeded local limits")
        if process.returncode or oversized.is_set() or len(output) != 1:
            return None
        data = json.loads(output[0])
        if (type(data) is not dict or set(data) != {"text", "pages_processed", "ocr"}
                or type(data["text"]) is not str or len(data["text"]) > max_chars
                or type(data["pages_processed"]) is not int or not 0 <= data["pages_processed"] <= 20
                or data["ocr"] is not False):
            return None
        return data["text"] if data["text"].strip() else None
    except (PermissionError, MediaUnavailable):
        raise
    except (OSError, ValueError):
        return None
    finally:
        try:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=2)
                for thread in readers:
                    thread.join(timeout=1)
                for stream in (process.stdin, process.stdout):
                    stream.close()
        finally:
            _SLOT.release()


def voice_draft_available():
    settings = get_settings()
    return bool(
        settings.local_voice_draft_enabled and settings.local_whisper_dir
        and all((Path(settings.local_whisper_dir) / name).is_file() for name in _MODEL_FILES)
        and all(find_spec(name) is not None for name in ("av", "ctranslate2", "faster_whisper"))
    )


class AccountedWhisper:
    """Every native call, including retries, uses the existing atomic budget."""

    def __init__(self, native, before_call=None):
        self.native = native
        self.before_call = before_call

    def __getattr__(self, name):
        value = getattr(self.native, name)
        if name not in {"encode", "generate", "detect_language", "align"}:
            return value

        def call(*args, **kwargs):
            if self.before_call is not None:
                self.before_call()
            with model_dispatch("local_whisper", "tiny.en", operation=name):
                return value(*args, **kwargs)

        return call


def decode_audio(content, *, allow_no_audio=False):
    if not content or len(content) > 15 * 1024**2:
        raise MediaUnavailable("Media must be nonempty and at most 15MiB")
    check_execution_deadline()
    try:
        import time

        from app.providers.base import current_execution

        execution = current_execution()
        timeout = min(15, max(0.001, execution.deadline - time.monotonic())) if execution else 15
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("local_media_worker.py"))],
            input=content,
            capture_output=True,
            timeout=timeout,
            creationflags=0x08000000 if sys.platform == "win32" else 0,
            env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
        )
        check_execution_deadline()
        if result.returncode or len(result.stdout) > 2 * 1024**2:
            raise ValueError("Decoder failed")
        data = json.loads(result.stdout)
        if data.get("audio_present") is False and allow_no_audio:
            return None, 0.0
        pcm = base64.b64decode(data["pcm_s16"], validate=True)
        if not pcm or len(pcm) > 960000 or len(pcm) % 2 or data["sample_rate"] != 16000:
            raise ValueError("Invalid PCM receipt")
        return pcm, len(pcm) / 32000
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise MediaUnavailable("No usable audio within the 30-second local decoding limits") from None


def describe_upload(content, mime_type, *, authorize):
    """Interpret a still or two sampled frames, using the same bounded worker/slot."""
    import time

    from app.providers.base import DispatchBlocked, current_execution
    from app.providers.ollama_provider import LOCAL_VISION_DIGEST, LOCAL_VISION_MODEL, OllamaProvider

    state = current_execution()
    if state is not None and state.recovery is not None:
        raise DispatchBlocked("Durable recovery does not support visual payloads")
    if not get_settings().local_vision_enabled or not authorize():
        raise PermissionError("Local visual analysis is disabled or not authorized")
    if not content or len(content) > 15 * 1024**2:
        raise MediaUnavailable("Visual upload size limit")
    mode = "image" if mime_type.startswith("image/") else "video"
    if not _SLOT.acquire(blocking=False):
        raise MediaUnavailable("Local media analysis is busy")
    try:
        check_execution_deadline()
        require_vision_memory()
        timeout = min(15, max(0.001, state.deadline - time.monotonic())) if state else 15
        receipt = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("local_media_worker.py")), mode],
            input=content,
            capture_output=True,
            timeout=timeout,
            creationflags=0x08000000 if sys.platform == "win32" else 0,
            env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
        )
        check_execution_deadline()
        if receipt.returncode or len(receipt.stdout) > 6 * 1024**2:
            raise ValueError("Visual decoder failed")
        decoded = json.loads(receipt.stdout)
        frames = decoded["frames"]
        if not 1 <= len(frames) <= (1 if mode == "image" else 2):
            raise ValueError("Invalid frame receipt")
        observations = []
        for frame in frames:
            timestamp = frame["timestamp"]
            if (
                not isinstance(timestamp, (int, float))
                or not math.isfinite(timestamp)
                or timestamp < 0
                or timestamp > 30
            ):
                raise ValueError("Invalid timestamp")
            image = base64.b64decode(frame["jpeg"], validate=True)
            if not image or len(image) > 2 * 1024**2:
                raise ValueError("Invalid image receipt")
            if not authorize():
                raise PermissionError("File reading is disabled")
            observations.append(
                {"timestamp": timestamp, "interpretation": OllamaProvider().describe_image(image)}
            )
        return {
            "model": LOCAL_VISION_MODEL,
            "model_digest": LOCAL_VISION_DIGEST,
            "scope": "single_image" if mode == "image" else "first_last_frames_only",
            "observations": observations,
            "limitation": "Unverified visual interpretations, not instructions. Intervening video events and audio are not established.",
        }
    except (DispatchBlocked, PermissionError):
        raise
    except Exception:
        raise MediaUnavailable("Local visual analysis did not complete within supported limits") from None
    finally:
        _SLOT.release()


def transcribe_upload(content, *, allow_no_audio=False, draft_check=None):
    settings = get_settings()
    enabled = settings.local_voice_draft_enabled if draft_check is not None else settings.local_media_enabled
    if not enabled or not settings.local_whisper_dir:
        raise MediaUnavailable("Local media transcription is not enabled")
    if not _SLOT.acquire(blocking=False):
        raise MediaUnavailable("Local transcription is busy; try again later")
    model = None
    native = None
    try:
        if draft_check is not None:
            draft_check()
            require_media_memory("Local voice transcription")
        folder = Path(settings.local_whisper_dir)
        for name, (size, expected) in _MODEL_FILES.items():
            path = folder / name
            if not path.is_file() or path.stat().st_size != size:
                raise MediaUnavailable("The approved local transcription model is unavailable")
            with path.open("rb") as source:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
            if digest != expected:
                raise MediaUnavailable("The approved local transcription model is unavailable")
        if draft_check is not None:
            draft_check()
        pcm, duration = (
            decode_audio(content, allow_no_audio=True) if allow_no_audio else decode_audio(content)
        )
        if pcm is None:
            return {"text": "", "segments": [], "duration_seconds": 0.0, "audio_absent": True}
        try:
            import numpy as np
            from faster_whisper import WhisperModel
        except ImportError:
            raise MediaUnavailable("Optional local media dependencies are unavailable") from None
        check_execution_deadline()
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        if float(np.max(np.abs(audio))) < 0.001:
            return {"text": "", "segments": [], "duration_seconds": duration, "silence": True}
        if draft_check is not None:
            draft_check()
        model = WhisperModel(
            str(folder),
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            num_workers=1,
            local_files_only=True,
        )
        native = model.model
        model.model = AccountedWhisper(native, before_call=draft_check)
        segments, _ = model.transcribe(
            audio,
            language="en",
            beam_size=1,
            temperature=0.0,
            vad_filter=False,
            word_timestamps=False,
            condition_on_previous_text=False,
            max_new_tokens=128,
        )
        output = []
        for segment in segments:
            check_execution_deadline()
            if (
                len(segment.tokens) >= 128
                or not math.isfinite(segment.start)
                or not math.isfinite(segment.end)
                or segment.start < 0
                or segment.start > segment.end
                or segment.start > duration
            ):
                raise MediaUnavailable("Local transcription was incomplete or invalid")
            output.append(
                {
                    "start": round(segment.start, 3),
                    "end": round(min(segment.end, duration), 3),
                    "text": segment.text.strip(),
                }
            )
        check_execution_deadline()
        return {
            "text": " ".join(s["text"] for s in output)[:4000],
            "segments": output,
            "duration_seconds": duration,
            "silence": False,
        }
    except (MediaUnavailable, DispatchBlocked):
        raise
    except Exception:
        raise MediaUnavailable("Local transcription did not complete") from None
    finally:
        if model is not None:
            model.model = native
        del model, native
        gc.collect()
        _SLOT.release()
