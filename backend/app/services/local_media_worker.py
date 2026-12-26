"""Isolated bounded media decoder. stdin=upload bytes, stdout=bounded JSON only."""

import base64
import ctypes
import io
import json
import math
import os
import sys

_JOB = None
MAX_BYTES = 15 * 1024 * 1024
MAX_SAMPLES = 30 * 16000
PDF_MAX_PAGES = 20
PDF_MAX_CHARS = 4000


def extract_pdf(content, max_chars=PDF_MAX_CHARS):
    """Native text only, inside the existing OS-limited process. Never OCR."""
    from pypdf import PdfReader

    if not content or len(content) > MAX_BYTES or type(max_chars) is not int or not 1 <= max_chars <= PDF_MAX_CHARS:
        raise ValueError("PDF limits")
    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted or len(reader.pages) > PDF_MAX_PAGES:
        raise ValueError("PDF pages or encryption limit")
    parts = []
    remaining = max_chars
    processed = 0
    for page in reader.pages:
        if remaining <= 0:
            break
        if processed:
            parts.append("\n")
            remaining -= 1
        if remaining <= 0:
            break
        # A single page may expand while parsing: OS memory/CPU and parent wall
        # limits contain it; an output slice alone is not a parser memory cap.
        text = page.extract_text() or ""
        parts.append(text[:remaining])
        remaining -= min(len(text), remaining)
        processed += 1
    return {"text": "".join(parts), "pages_processed": processed, "ocr": False}


def jpeg_frame(image):
    from PIL import Image

    if image.width * image.height > 8 * 1024**2:
        raise ValueError("Image pixel limit")
    image = image.convert("RGB")
    image.thumbnail((512, 512))
    # Fresh pixel image: no EXIF, GPS, comment or arbitrary input metadata.
    clean = Image.frombytes("RGB", image.size, image.tobytes())
    output = io.BytesIO()
    clean.save(output, format="JPEG", quality=85)
    if len(output.getvalue()) > 2 * 1024**2:
        raise ValueError("Image output limit")
    return base64.b64encode(output.getvalue()).decode("ascii")


def decode_visual(content, mode):
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Upload size limit")
    if mode == "image":
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(content)) as image:
            if (
                image.format not in {"PNG", "JPEG", "WEBP"}
                or getattr(image, "n_frames", 1) != 1
                or image.width * image.height > 8 * 1024**2
            ):
                raise ValueError("Unsupported image")
            return {
                "frames": [{"timestamp": 0.0, "jpeg": jpeg_frame(ImageOps.exif_transpose(image))}],
                "scope": "single_image",
            }
    import av

    options = {"protocol_whitelist": "pipe", "format_whitelist": "mov,matroska,webm"}
    with av.open(io.BytesIO(content), mode="r", options=options) as container:
        if container.duration is not None and container.duration / av.time_base > 30.1:
            raise ValueError("Video duration limit")
        if not container.streams.video:
            raise ValueError("No video stream")
        stream = container.streams.video[0]
        if (
            not stream.codec_context.width
            or not stream.codec_context.height
            or stream.codec_context.width > 1920
            or stream.codec_context.height > 1080
        ):
            raise ValueError("Video resolution limit")
        stream.codec_context.thread_count = 1
        first = last = origin = None
        for count, frame in enumerate(container.decode(stream)):
            if count >= 900 or frame.width > 1920 or frame.height > 1080 or frame.time is None:
                raise ValueError("Video frame limit")
            if not math.isfinite(frame.time):
                raise ValueError("Invalid frame clock")
            if origin is None:
                origin = frame.time
                first = {"timestamp": 0.0, "jpeg": jpeg_frame(frame.to_image())}
            timestamp = float(frame.time - origin)
            if timestamp < 0 or timestamp > 30:
                raise ValueError("Video timeline limit")
            last = frame
        if first is None:
            raise ValueError("Empty video")
        frames = [first]
        if timestamp > 0:
            frames.append({"timestamp": round(timestamp, 3), "jpeg": jpeg_frame(last.to_image())})
        return {
            "frames": frames,
            "scope": "first_last_decodable_frames_only",
            "timestamp_basis": "seconds from first decoded frame; intervening events unknown",
        }


def constrain():
    """Apply OS limits before importing codecs or reading untrusted data."""
    global _JOB
    if os.name != "nt":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        return
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_int64),
            ("job_time", ctypes.c_int64),
            ("flags", w.DWORD),
            ("min_working", ctypes.c_size_t),
            ("max_working", ctypes.c_size_t),
            ("processes", w.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority", w.DWORD),
            ("scheduling", w.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("basic", Basic),
            ("io", ctypes.c_uint64 * 6),
            ("process_memory", ctypes.c_size_t),
            ("job_memory", ctypes.c_size_t),
            ("peak_process", ctypes.c_size_t),
            ("peak_job", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.GetCurrentProcess.restype = w.HANDLE
    _JOB = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags = 0x100 | 0x2 | 0x2000  # process memory, CPU time, kill on close
    limits.basic.process_time = 10 * 10_000_000
    limits.process_memory = 512 * 1024**2
    if not _JOB or not kernel.SetInformationJobObject(_JOB, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise RuntimeError("Decoder limit unavailable")
    if not kernel.AssignProcessToJobObject(_JOB, kernel.GetCurrentProcess()):
        raise RuntimeError("Decoder isolation unavailable")


def decode(content):
    import av

    if not content or len(content) > MAX_BYTES:
        raise ValueError("Upload size limit")
    options = {"protocol_whitelist": "pipe", "format_whitelist": "mov,matroska,webm,wav,mp3,ogg,flac"}
    pcm = bytearray()
    with av.open(io.BytesIO(content), mode="r", options=options) as container:
        if container.duration is not None and container.duration / av.time_base > 30.1:
            raise ValueError("Duration limit")
        if not container.streams.audio:
            return {"audio_present": False}
        stream = container.streams.audio[0]
        if stream.codec_context.sample_rate > 192000 or len(stream.codec_context.layout.channels) > 8:
            raise ValueError("Audio format limit")
        stream.codec_context.thread_count = 1
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        count = 0
        for frame in container.decode(stream):
            count += 1
            if count > 4096:
                raise ValueError("Frame count limit")
            for converted in resampler.resample(frame):
                pcm.extend(converted.to_ndarray().tobytes())
                if len(pcm) > MAX_SAMPLES * 2:
                    raise ValueError("Decoded duration limit")
        for converted in resampler.resample(None):
            pcm.extend(converted.to_ndarray().tobytes())
    if not pcm or len(pcm) > MAX_SAMPLES * 2:
        raise ValueError("Decoded duration limit")
    return {
        "pcm_s16": base64.b64encode(pcm).decode("ascii"),
        "sample_rate": 16000,
        "duration_seconds": len(pcm) / 32000,
        "audio_stream_index": stream.index,
    }


if __name__ == "__main__":
    try:
        constrain()
        content = sys.stdin.buffer.read(MAX_BYTES + 1)
        mode = sys.argv[1] if len(sys.argv) >= 2 else "audio"
        if mode not in {"audio", "image", "video", "pdf"}:
            raise ValueError("Unknown decoder mode")
        if mode == "pdf":
            # UTF-8 keeps 4,000 non-BMP characters within the parent pipe cap;
            # default ASCII JSON escaping can otherwise require 48,000 bytes.
            result = json.dumps(extract_pdf(content, int(sys.argv[2])), ensure_ascii=False)
            sys.stdout.buffer.write(result.encode("utf-8"))
        else:
            print(json.dumps(decode(content) if mode == "audio" else decode_visual(content, mode)))
    except Exception:
        print('{"error":"Media cannot be decoded within local limits"}')
        sys.exit(1)
