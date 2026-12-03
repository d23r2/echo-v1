"""Resumable public-paper benchmark against an isolated, authenticated Echo.

No live configuration/data/model downloads. Run collect, apply (curated input),
review (independent execution report), then verify. Every run starts/stops an
actual loopback backend over the same protected isolated SQLite/Chroma/Library.
Credentials are fresh random in-memory values, never printed or serialized.
"""

import argparse
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx

REPOSITORY = Path(__file__).resolve().parents[1]
PAPERS = ["2201.11903v6", "2205.11916v4", "2203.11171v4", "2409.12183v3", "2305.04388v2"]
CLAIM = "Always requesting step-by-step reasoning is a reliable, cost-effective default across LLM tasks."


def configure(root):
    from echo_recovery import no_reparse, private_directory

    root = no_reparse(root)
    allowed = Path("D:/EchoSecureBackups/Task12").resolve()
    if root == allowed or allowed not in root.parents:
        raise ValueError("Benchmark requires its own protected Task12 subdirectory")
    private_directory(allowed)
    private_directory(root)
    for name, value in {
        "DATABASE_URL": f"sqlite:///{(root / 'echo.db').as_posix()}",
        "CHROMA_DIR": str(root / "chroma"), "ATTACHMENTS_DIR": str(root / "attachments"),
        "AUTH_DB_PATH": str(root / "auth" / "credentials.sqlite3"),
        "SCIENTIFIC_RESEARCH_ENABLED": "true", "AUTH_ALLOWED_HOSTS": "127.0.0.1,localhost",
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
        "ANONYMIZED_TELEMETRY": "False", "DEFAULT_PROVIDER": "ollama", "FREE_MODE": "true",
        "CLOUD_FALLBACK_ENABLED": "false", "WEB_SEARCH_ENABLED": "false",
    }.items():
        os.environ[name] = value
    for name in list(os.environ):
        if name.endswith("_API_KEY"):
            os.environ.pop(name)
    sys.path.insert(0, str(REPOSITORY / "backend"))
    return root


def write(root, name, value):
    path = root / name
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def acceptance(dossier):
    records = dossier["records"]
    sources = {r["id"]: r["data"]["identifier"].split("v")[0] for r in records if r["kind"] == "source"}
    evidence = [r for r in records if r["kind"] == "evidence"]
    cited = {r["data"]["source_id"] for r in evidence}
    if len(set(sources.values())) < 5 or not set(sources).issubset(cited):
        raise ValueError("Benchmark requires five unique relevant papers with traceable evidence each")
    if not any(r["data"]["relation"] == "contradicts" for r in evidence):
        raise ValueError("Benchmark contradictory study missing")
    if not any(r["kind"] == "judgment" for r in records) or not dossier["review_current"]:
        raise ValueError("Benchmark judgment or current independent review missing")


def process_resources(process):
    """Actual launch-process counters; Windows venv interpreter children are excluded."""
    if os.name != "nt":
        return {"measurement": "Server counters unavailable on this platform"}
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak", "working", "pool_peak", "pool", "nonpaged_peak", "nonpaged", "pagefile", "pagefile_peak")]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    api = ctypes.WinDLL("psapi")
    api.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    api.GetProcessMemoryInfo.restype = wintypes.BOOL
    if not api.GetProcessMemoryInfo(int(process._handle), ctypes.byref(counters), counters.cb):
        return {"measurement": "Server memory counter query failed"}
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    creation, end, system, user = (wintypes.FILETIME() for _ in range(4))
    ok = kernel.GetProcessTimes(int(process._handle), ctypes.byref(creation), ctypes.byref(end), ctypes.byref(system), ctypes.byref(user))
    cpu = sum((v.dwHighDateTime << 32) + v.dwLowDateTime for v in (system, user)) / 10_000_000 if ok else None
    return {"launched_process_peak_working_set_mib": round(counters.peak / 1024**2, 2), "launched_process_cpu_seconds": cpu,
            "scope": "Popen launch process only; Windows venv may spawn the real interpreter, excluded here. Parser children, services and energy excluded"}


def run(root, stage, input_path, port):
    root = configure(root)
    # Fail before changing even isolated auth if another service owns this port.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
    from app.auth import AuthStore

    password = secrets.token_urlsafe(32)
    AuthStore(str(root / "auth" / "credentials.sqlite3")).setup(password, reset=True)
    started = time.perf_counter()
    process = None
    with (root / "server.log").open("ab") as log:
        try:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                 "--port", str(port), "--no-access-log", "--log-level", "warning"],
                cwd=REPOSITORY / "backend", stdout=log, stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=180, trust_env=False,
                              headers={"X-Echo-Client": "1"}) as client:
                for _ in range(240):
                    if process.poll() is not None:
                        raise RuntimeError("Isolated backend exited; inspect protected server log")
                    try:
                        if client.get("/api/health").status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Isolated backend readiness timeout")
                login = client.post("/api/auth/login", json={"password": password})
                login.raise_for_status()
                client.headers["Authorization"] = "Bearer " + login.json()["token"]

                def post(path, value):
                    response = client.post(path, json={"confirmed": True, **value})
                    response.raise_for_status()
                    return response.json()

                case = post("/api/atlas/research/cases", {
                    "operation_key": "cot-benchmark-v1", "claim": CLAIM, "author": "Task12 implementer",
                    "scope": "Five original published studies; task/model generalisation and inference-cost limitations. No new model experiment.",
                })
                case_id = case["id"]
                prefix = f"/api/atlas/research/cases/{case_id}"
                if stage == "collect":
                    for identifier in PAPERS:
                        post(prefix + "/sources", {"operation_key": identifier.replace(".", "_"), "identifier": identifier})
                        snapshot = client.get(prefix)
                        snapshot.raise_for_status()
                        write(root, "dossier.json", snapshot.json())
                elif stage == "apply":
                    data = json.loads(input_path.read_text(encoding="utf-8"))
                    ids = {}
                    for payload in data["evidence"]:
                        entry = post(prefix + "/evidence", payload)
                        ids[payload["operation_key"]] = entry["id"]
                    judgment = data["judgment"]
                    for key in ("supporting", "contradicting"):
                        judgment[key] = [ids.get(item, item) for item in judgment[key]]
                    post(prefix + "/judgments", judgment)
                elif stage == "review":
                    post(prefix + "/reviews", json.loads(input_path.read_text(encoding="utf-8")))
                response = client.get(prefix)
                response.raise_for_status()
                snapshot = response.json()
                write(root, "dossier.json", snapshot)
                checked = client.post(prefix + "/verify?confirmed=true")
                checked.raise_for_status()
                if stage == "collect":
                    from app.db import SessionLocal
                    from app.models import LibraryItem
                    from app.services.scientific_sources import load

                    with SessionLocal() as db:
                        page_index = {r["id"]: {"citation": r["data"], "pages": load(db.get(LibraryItem, r["data"]["library_id"]))[1]}
                                      for r in snapshot["records"] if r["kind"] == "source"}
                    write(root, "paper-pages.json", page_index)
                if stage == "verify":
                    acceptance(snapshot)
                    # Actual cached MiniLM semantic mirror, after a fresh process.
                    search = client.get("/api/atlas/search", params={"q": CLAIM, "top_k": 100})
                    search.raise_for_status()
                    expected = {case_id, *(r["id"] for r in snapshot["records"])}
                    if not expected.issubset({r["id"] for r in search.json()}):
                        raise ValueError("Restart semantic retrieval did not recover benchmark records")
                    with sqlite3.connect(root / "echo.db") as db:
                        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
                        if integrity != "ok":
                            raise ValueError("Isolated SQLite integrity failure")
                    checked = {**checked.json(), "sqlite_integrity": integrity, "semantic_records": len(expected),
                               "review_current": snapshot["review_current"], "fresh_process_restart": True}
                else:
                    checked = checked.json()
                result = {"stage": stage, "case_id": case_id, "verification": checked,
                          "elapsed_seconds": round(time.perf_counter() - started, 2),
                          "model_inference_calls": 0, "embedding": "real cached all-MiniLM-L6-v2, HF offline",
                          "additional_spend_aud": 0, "isolation": "separate loopback backend, no live data",
                          "resources": process_resources(process),
                          "unique_original_artifact_bytes": sum(r["data"]["bytes"] for r in snapshot["records"] if r["kind"] == "source")}
                write(root, f"{stage}-result.json", result)
                print(json.dumps(result, indent=2))
        finally:
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=20)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--stage", choices=["collect", "apply", "review", "verify"], required=True)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--port", type=int, default=8122)
    args = parser.parse_args()
    if args.stage in {"apply", "review"} and args.input is None:
        parser.error("This stage requires curated input; no evidence or review is invented")
    run(args.root, args.stage, args.input, args.port)
