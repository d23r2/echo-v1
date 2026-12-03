"""Bounded synthetic benchmark of already-installed, local Ollama models.

No application imports, private prompts, downloads or provider fallback. Timings
are Ollama-reported nanoseconds; memory readings are snapshots, not peak claims.
"""

import argparse
import ctypes
import json
import platform
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

CASES = (
    ("arithmetic", "Return only JSON with answer equal to 17 * 19.", 323),
    ("list", "Return only JSON with answer equal to the list [1,2,3] reversed.", [3, 2, 1]),
    ("uncertainty", 'No evidence is supplied for a claim. Return only JSON with answer "insufficient evidence".',
     "insufficient evidence"),
)


def local_url(value):
    parsed = urllib.parse.urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {"", "/"}):
        raise ValueError("Loopback HTTP endpoint required")
    return value.rstrip("/")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirect refused")


def request(base, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
    # Never inherit an outbound HTTP proxy, even for a loopback target.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=90) as response:
        return json.load(response)


def memory_snapshot():
    if platform.system() != "Windows":
        return {"available_bytes": None, "total_bytes": None}

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ("total", "available", "page_total", "page_free", "virtual_total", "virtual_free", "extended")]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return {"available_bytes": None, "total_bytes": None}
    return {"available_bytes": status.available, "total_bytes": status.total}


def run_benchmark(base, models, context=4096, max_model_bytes=6 * 1024**3):
    base = local_url(base)
    if not 512 <= context <= 32768 or not models:
        raise ValueError("Explicit models and bounded context required")
    inventory = request(base, "/api/tags").get("models", [])
    installed = {item["name"]: item for item in inventory}
    # Resolve all requested names before any inference; never silently pull or
    # benchmark a cloud-backed model listed by a local Ollama server.
    if any(name not in installed for name in models):
        raise ValueError("Requested model is not installed")
    for name in models:
        item = installed[name]
        if ("cloud" in name.lower() or item.get("remote_host") or item.get("remote_model")
                or not isinstance(item.get("size"), int) or item["size"] <= 0):
            raise ValueError("Locally stored model required")
    if request(base, "/api/ps").get("models"):
        raise ValueError("Existing resident models: refuse to disrupt another workload")
    report = {"at": datetime.now(UTC).isoformat(), "context": context,
              "version": request(base, "/api/version").get("version"),
              "inventory": [{"name": i["name"], "bytes": i["size"]} for i in inventory],
              "runs": [], "skipped": [], "errors": [], "limitations": [
                  "Three synthetic sanity checks do not establish general reasoning/personality quality.",
                  "Memory readings are snapshots; power/energy and transient peaks are not measured."]}
    for name in models:
        if installed[name]["size"] > max_model_bytes:
            report["skipped"].append({"model": name, "reason": "model_exceeds_admission_limit"})
            continue
        try:
            for case, prompt, expected in CASES:
                before = memory_snapshot()
                started = time.monotonic()
                result = request(base, "/api/chat", {
                    "model": name, "messages": [{"role": "user", "content": prompt}],
                    "stream": False, "format": "json", "keep_alive": "2m",
                    "options": {"num_ctx": context, "num_predict": 64, "temperature": 0, "seed": 0},
                })
                elapsed = time.monotonic() - started
                try:
                    correct = json.loads(result.get("message", {}).get("content", "")).get("answer") == expected
                except (ValueError, AttributeError):
                    correct = False
                resident = request(base, "/api/ps").get("models", [])
                duration = result.get("eval_duration", 0)
                row = {"model": name, "case": case, "correct": correct,
                       "wall_seconds": round(elapsed, 3), "memory_before": before,
                       "memory_after": memory_snapshot(),
                       "resident": [{k: m.get(k) for k in ("name", "size", "size_vram", "context_length")}
                                    for m in resident],
                       "tokens_per_second": result.get("eval_count", 0) * 1e9 / duration if duration else None}
                row.update({k: result.get(k) for k in ("total_duration", "load_duration", "prompt_eval_count",
                                                      "prompt_eval_duration", "eval_count", "eval_duration")})
                report["runs"].append(row)
                print(json.dumps({"model": name, "case": case, "correct": correct,
                                  "seconds": row["wall_seconds"], "tps": row["tokens_per_second"]}), flush=True)
        except Exception as exc:
            report["errors"].append({"model": name, "category": "inference_failed",
                                     "exception_class": type(exc).__name__, "status": getattr(exc, "code", None)})
        finally:
            # Only this benchmark's selected model is unloaded, including a
            # failed call; unrelated pre-existing residents were refused above.
            try:
                request(base, "/api/generate", {"model": name, "keep_alive": 0, "stream": False})
            except Exception as exc:
                report["errors"].append({"model": name, "category": "cleanup_failed",
                                         "exception_class": type(exc).__name__})
        if report["errors"]:
            break  # Stop loading more models after a genuine failure.
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--context", type=int, default=4096)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Use a new output file in an existing directory")
    try:
        report = run_benchmark(args.base_url, args.models, args.context)
    except Exception:
        # HTTP responses/exceptions may contain context; never print them.
        parser.exit(1, "Local benchmark failed; no download/fallback attempted.\n")
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    if report["errors"]:
        parser.exit(1, "Local benchmark failed; partial metrics saved. No fallback attempted.\n")


if __name__ == "__main__":
    main()
