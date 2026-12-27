"""Small host/guest memory boundary; no listener, permission grant or model call."""
import hashlib
import json
import math
import os
import re
import stat
import threading
import time
from pathlib import Path

MAX_BYTES = 2048
MAX_AGE_MS = 2000
FUTURE_TOLERANCE_MS = 500
_SESSION = re.compile(r"[0-9a-f]{32}")
_lock = threading.Lock()
_last = None


class HostResourceUnavailable(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__("Host resource telemetry unavailable: " + code)


def guest_requires_host():
    """Known Docker/Podman/WSL boundaries. Operators can require other VMs too."""
    try:
        if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            return True
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower()
    except OSError:
        raise HostResourceUnavailable("HOST_DETECTION") from None


def _read_only_mount(descriptor):
    return bool(os.fstatvfs(descriptor).f_flag & os.ST_RDONLY)


def _read_source(path):
    # RO mount is a deployment trust boundary, not cryptographic attestation.
    # Its host-side publisher directory must be owner-controlled (see script).
    if not path.is_absolute() or any(p.is_symlink() for p in (path, *path.parents)):
        raise HostResourceUnavailable("UNTRUSTED_PATH")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    try:
        if not _read_only_mount(descriptor):
            raise HostResourceUnavailable("WRITABLE_SOURCE")
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
            raise HostResourceUnavailable("SOURCE_SIZE_TYPE")
        value = os.read(descriptor, MAX_BYTES + 1)
        if not 0 < len(value) <= MAX_BYTES:
            raise HostResourceUnavailable("SOURCE_SIZE_TYPE")
        return value
    finally:
        os.close(descriptor)


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise HostResourceUnavailable("DUPLICATE_FIELD")
        value[key] = item
    return value


def read_host_sample(path, expected_session):
    """Read one owner-configured RO snapshot; reject stale and rollback data.

    Fresh identical observations may be reread: they are not dispatch grants.
    Stop/recovery/model accounting remain with the existing execution owner.
    """
    global _last
    if type(expected_session) is not str or _SESSION.fullmatch(expected_session) is None:
        raise HostResourceUnavailable("SESSION_CONFIG")
    try:
        with _lock:
            raw = _read_source(Path(path))
            value = json.loads(raw, object_pairs_hook=_object)
            keys = {"version", "publisher_session", "publisher_pid", "sequence",
                    "observed_unix_ms", "uptime_ms", "available_bytes", "total_bytes"}
            if type(value) is not dict or type(value.get("version")) is not int or value["version"] not in (1, 2):
                raise HostResourceUnavailable("SCHEMA")
            managed = value["version"] == 2
            if managed:
                keys |= {"publisher_run", "generation"}
            if set(value) != keys:
                raise HostResourceUnavailable("SCHEMA")
            if value["publisher_session"] != expected_session:
                raise HostResourceUnavailable("SESSION_MISMATCH")
            if managed and (type(value["publisher_run"]) is not str
                            or _SESSION.fullmatch(value["publisher_run"]) is None):
                raise HostResourceUnavailable("SCHEMA")
            for key in keys - {"publisher_session", "publisher_run"}:
                if type(value[key]) is not int or not 0 <= value[key] < 2**63:
                    raise HostResourceUnavailable("SCHEMA")
            if (value["publisher_pid"] == 0 or value["sequence"] == 0
                    or (managed and value["generation"] == 0)
                    or not 0 <= value["available_bytes"] <= value["total_bytes"] or value["total_bytes"] == 0):
                raise HostResourceUnavailable("SCHEMA")
            age = time.time_ns() // 1_000_000 - value["observed_unix_ms"]
            if age > MAX_AGE_MS or age < -FUTURE_TOLERANCE_MS:
                raise HostResourceUnavailable("STALE_OR_FUTURE")
            now = time.monotonic_ns() // 1_000_000
            identity = (str(Path(path)), expected_session)
            digest = hashlib.sha256(raw).digest()
            if _last is not None and _last["identity"] == identity:
                old = _last
                if value["version"] != old["version"]:
                    raise HostResourceUnavailable("PROTOCOL_CHANGE")
                generation = value.get("generation", 0)
                if generation < old["generation"] or value["observed_unix_ms"] < old["wall"]:
                    raise HostResourceUnavailable("ROLLBACK")
                restart = managed and generation > old["generation"]
                if restart and value["publisher_run"] == old["run"]:
                    raise HostResourceUnavailable("INVALID_RESTART")
                if not restart and (value["publisher_pid"] != old["pid"] or value["sequence"] < old["sequence"]
                        or value.get("publisher_run") != old["run"]
                        or value["uptime_ms"] < old["uptime"] or value["observed_unix_ms"] < old["wall"]):
                    raise HostResourceUnavailable("ROLLBACK")
                if not restart and value["sequence"] == old["sequence"]:
                    if digest != old["digest"]:
                        raise HostResourceUnavailable("ALTERED_SEQUENCE")
                    if old["initial_age"] + now - old["received"] > MAX_AGE_MS:
                        raise HostResourceUnavailable("STALE_MONOTONIC")
                    return value
            _last = dict(identity=identity, sequence=value["sequence"], pid=value["publisher_pid"],
                         version=value["version"], generation=value.get("generation", 0),
                         run=value.get("publisher_run"),
                         uptime=value["uptime_ms"], wall=value["observed_unix_ms"], digest=digest,
                         initial_age=max(age, 0), received=now)
            return value
    except HostResourceUnavailable:
        raise
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        raise HostResourceUnavailable("UNAVAILABLE_OR_INVALID") from None


def apply_host_boundary(guest, *, settings=None):
    from app.config import get_settings

    settings = settings or get_settings()
    if not (settings.host_resource_required or guest_requires_host()):
        return guest
    if not settings.host_resource_snapshot_path:
        raise HostResourceUnavailable("MISSING_SOURCE")
    sample = read_host_sample(settings.host_resource_snapshot_path, settings.host_resource_publisher_session)
    available = guest["available_mib"]
    if type(available) not in (int, float) or not math.isfinite(available) or available < 0:
        raise HostResourceUnavailable("GUEST_SAMPLE")
    host_mib = sample["available_bytes"] / 1048576
    return {**guest, "available_mib": min(available, host_mib),
            "guest_available_mib": available, "host_available_mib": host_mib,
            "memory_scope": "host_and_guest_minimum"}
