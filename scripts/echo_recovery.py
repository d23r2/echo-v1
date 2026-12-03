"""Shared implementation for Echo's existing backup/restore commands.

No model/app initialisation. Restore uses only the Python standard library;
backup uses the project's already-installed python-dotenv for storage validation.
"""

import argparse
import ast
import contextlib
import csv
import ctypes
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

FORMAT = "echo-recovery-v2"
TOOLS = ("backup_echo_data.ps1", "restore_echo_data.ps1", "echo_recovery.py", "register_echo_backup.ps1")


class RecoveryError(Exception):
    """Only the fixed code may be printed; never raw file/configuration values."""


def require(condition, code):
    if not condition:
        raise RecoveryError(code)


def run(args, **kwargs):
    result = subprocess.run(args, capture_output=True, **kwargs)
    require(result.returncode == 0, "EXTERNAL_COMMAND_FAILED")
    return result.stdout


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def no_reparse(path):
    """Check every existing ancestor, including Windows junctions/ADS aliases."""
    path = Path(os.path.abspath(path))
    require(not any(":" in p or p.endswith((" ", ".")) for p in path.parts[1:]), "AMBIGUOUS_PATH")
    for item in (path, *path.parents):
        if item.exists() or item.is_symlink():
            attrs = item.lstat()
            require(not stat.S_ISLNK(attrs.st_mode) and
                    not (getattr(attrs, "st_file_attributes", 0) & 0x400), "REPARSE_PATH")
    return path.resolve()


def related(a, b):
    return a == b or a in b.parents or b in a.parents


def secure(path, directory=False):
    """Reuse Task 08's exact protected DACL approach, standalone for recovery."""
    if os.name != "nt":
        path.chmod(0o700 if directory else 0o600)
        return
    from ctypes import wintypes

    flags = subprocess.CREATE_NO_WINDOW
    identity = run(["whoami", "/user", "/fo", "csv", "/nh"], text=True, creationflags=flags)
    sid = next(csv.reader(identity.strip().splitlines()))[1]
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    api.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
    api.GetSecurityDescriptorDacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL),
                                            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.BOOL)]
    api.GetSecurityDescriptorDacl.restype = wintypes.BOOL
    api.SetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
                                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    api.SetNamedSecurityInfoW.restype = wintypes.DWORD
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    descriptor = ctypes.c_void_p()
    inheritance = "OICI" if directory else ""
    sddl = f"D:P(A;{inheritance};FA;;;{sid})"
    require(api.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor), None),
            "ACL_FAILED")
    try:
        present, defaulted, dacl = wintypes.BOOL(), wintypes.BOOL(), ctypes.c_void_p()
        require(api.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present), ctypes.byref(dacl),
                                              ctypes.byref(defaulted)), "ACL_FAILED")
        require(api.SetNamedSecurityInfoW(str(path), 1, 0x80000004, None, None, dacl, None) == 0, "ACL_FAILED")
    finally:
        kernel.LocalFree(descriptor)


def private_directory(path):
    path = no_reparse(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    secure(path, True)
    return path


def walk_files(root, skip_top=()):
    """Do not traverse source or restored junctions/symlinks."""
    root = no_reparse(root)
    for item in root.iterdir():
        if item.name in skip_top:
            continue
        no_reparse(item)
        if item.is_dir():
            yield from walk_files(item)
        else:
            require(item.is_file(), "UNSUPPORTED_FILE")
            yield item


def protected_roots(source):
    roots = {no_reparse(source)}
    implementation = Path(__file__).resolve().parent.parent
    if (implementation / ".git").exists():
        roots.add(implementation)
    if (source / ".git").exists():
        output = run(["git", "-C", str(source), "worktree", "list", "--porcelain"], text=True)
        roots.update(Path(line[9:]).resolve() for line in output.splitlines() if line.startswith("worktree "))
    return roots


def external_path(path, source, extra=()):
    path = no_reparse(path)
    require(not any(related(path, p) for p in (*protected_roots(source), *extra)), "UNSAFE_DESTINATION")
    return path


def managed_root(output, source):
    output = external_path(output, source)
    marker = output / ".echo-backup-root.json"
    if output.exists() and any(output.iterdir()):
        require(marker.is_file() and read_json(marker).get("source") == str(source), "OUTPUT_ROOT_NOT_MANAGED")
    private_directory(output)
    write_json(marker, {"format": FORMAT, "source": str(source)})
    return output


@contextlib.contextmanager
def source_lock(source):
    path = no_reparse(source / "backend" / "data" / ".echo-backup.lock")
    with path.open("a+b") as stream:
        secure(path)
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RecoveryError("BACKUP_ALREADY_RUNNING") from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


@contextlib.contextmanager
def attempt_status(output):
    try:
        yield
    except BaseException as error:
        code = str(error) if isinstance(error, RecoveryError) else "RECOVERY_OPERATION_FAILED"
        write_json(output / "last-attempt.json", {"status":"failed", "code":code,
                   "finished_at":datetime.now(UTC).isoformat()})
        raise


class DockerBackend:
    def __init__(self, identifier):
        self.identifier = identifier

    def info(self):
        return json.loads(run(["docker", "inspect", self.identifier]))[0]

    def stop(self):
        run(["docker", "stop", "--time", "180", self.identifier])
        info = self.info()
        require(not info["State"]["Running"] and info["State"]["ExitCode"] == 0, "BACKEND_NOT_GRACEFULLY_STOPPED")

    def start(self):
        run(["docker", "start", self.identifier])
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            info = self.info()
            if info["State"].get("Health", {}).get("Status") == "healthy":
                return
            require(info["State"]["Running"], "BACKEND_RESUME_FAILED")
            time.sleep(0.5)
        raise RecoveryError("BACKEND_RESUME_FAILED")


def find_backend(source):
    if not shutil.which("docker"):
        return None
    ids = run(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.service=backend"], text=True).split()
    matches = []
    for identifier in ids:
        backend = DockerBackend(identifier)
        info = backend.info()
        working = info["Config"].get("Labels", {}).get("com.docker.compose.project.working_dir", "")
        if working and Path(working).resolve() == source:
            mounts = [m for m in info["Mounts"] if m["Destination"] == "/app/data"]
            require(len(mounts) == 1 and Path(mounts[0]["Source"]).resolve() == source / "backend" / "data",
                    "UNEXPECTED_DATA_MOUNT")
            matches.append(backend)
    require(len(matches) <= 1, "AMBIGUOUS_BACKEND")
    return matches[0] if matches else None


@contextlib.contextmanager
def quiescent(backend, quiesce, writers_stopped):
    require(bool(quiesce) != bool(writers_stopped), "SELECT_QUIESCE_OR_WRITERS_STOPPED")
    require(not quiesce or backend is not None, "BACKEND_NOT_IDENTIFIED")
    running = bool(backend and backend.info()["State"]["Running"])
    require(not running or quiesce, "BACKEND_STILL_RUNNING")
    owned_stop = False
    try:
        if running:
            owned_stop = True
            backend.stop()
        yield
    finally:
        if owned_stop and not backend.info()["State"]["Running"]:
            backend.start()


def validate_storage(source, runtime):
    # Existing dependency; never import the app, models, providers or an embedding model.
    from dotenv import dotenv_values

    values = {name.upper():value for name, value in
              dotenv_values(source / "backend" / ".env", interpolate=False).items()}
    defaults = {"DATABASE_URL": "sqlite:///./data/echo.db", "CHROMA_DIR": "./data/chroma",
                "ATTACHMENTS_DIR": "./data/attachments", "AUTH_DB_PATH": "./data/auth/credentials.sqlite3"}
    expected = {"DATABASE_URL": "echo.db", "CHROMA_DIR": "chroma", "ATTACHMENTS_DIR": "attachments",
                "AUTH_DB_PATH": "auth/credentials.sqlite3"}
    if runtime is None:
        # Echo's BaseSettings is case-insensitive and process environment wins
        # over dotenv. Read field names only; never execute app/model code.
        names = set(values) | set(defaults)
        config = source / "backend" / "app" / "config.py"
        if config.is_file():
            tree = ast.parse(config.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name == "Settings":
                    names.update(stmt.target.id.upper() for stmt in node.body
                                 if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name))
        runtime = {name.upper():value for name, value in os.environ.items() if name.upper() in names}
    else:
        # Container Config.Env is authoritative; never apply host overrides to it.
        runtime = {name.upper():value for name, value in runtime.items()}
    values.update(runtime)
    for name, default in defaults.items():
        value = values.get(name, default)
        require(isinstance(value, str) and value and "$" not in value, "UNRESOLVED_STORAGE_CONFIGURATION")
        if name == "DATABASE_URL":
            require(value.startswith("sqlite:///") and "?" not in value, "UNSUPPORTED_DATABASE_URL")
            value = value[len("sqlite:///"):]
        if value.startswith("/app/data/"):
            path = source / "backend" / "data" / value[len("/app/data/"):]
        else:
            path = Path(value)
            if not path.is_absolute():
                path = source / "backend" / path
        require(no_reparse(path) == source / "backend" / "data" / expected[name], "STORAGE_OUTSIDE_SNAPSHOT")
    return runtime


def database_report(path, auth=False):
    path = no_reparse(path)
    with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "DATABASE_INTEGRITY_FAILED")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(), "FOREIGN_KEY_FAILED")
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        def quote(s):
            return '"' + s.replace('"', '""') + '"'
        counts = {t: db.execute("SELECT count(*) FROM " + quote(t)).fetchone()[0] for t in tables}
        result = {"integrity_check": "ok", "foreign_key_violations": 0, "record_counts": counts}
        if auth:
            row = db.execute("SELECT salt, hash FROM credential WHERE id=1").fetchone()
            require(row is not None and isinstance(row[0], bytes) and len(row[0]) == 16 and
                    isinstance(row[1], bytes) and len(row[1]) == 64, "AUTHENTICATION_DATA_INVALID")
        else:
            require("schema_version" in tables, "SCHEMA_VERSION_MISSING")
            result["schema_version"] = db.execute("SELECT version FROM schema_version WHERE id='singleton'").fetchone()[0]
        return result


def snapshot_database(source, target):
    with contextlib.closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with contextlib.closing(sqlite3.connect(target)) as dst:
            src.backup(dst)


def copy_tree(source, target, skip=(), skip_top=()):
    target.mkdir(parents=True, exist_ok=True)
    for path in walk_files(source, skip_top):
        relative = path.relative_to(source)
        if relative.as_posix() in skip:
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)


def manifest_entries(root):
    return [{"path":p.relative_to(root).as_posix(), "bytes":p.stat().st_size, "sha256":digest(p)}
            for p in sorted(walk_files(root)) if p != root / "manifest.json"]


def make_snapshot(source, destination, runtime):
    data = source / "backend" / "data"
    for relative in ("echo.db", "chroma", "attachments", "auth/credentials.sqlite3"):
        require((data / relative).exists(), "ESSENTIAL_DATA_MISSING")
    config = destination / "configuration"
    config.mkdir()
    skipped = {".echo-backup.lock", "echo.db", "echo.db-wal", "echo.db-shm", "auth/credentials.sqlite3",
               "auth/credentials.sqlite3-wal", "auth/credentials.sqlite3-shm"}
    excluded = {p.name for p in data.iterdir() if p.name == "backups" or p.name.startswith("pre-restore-")}
    copy_tree(data, destination / "data", skipped, excluded)
    for relative in ("echo.db", "auth/credentials.sqlite3"):
        (destination / "data" / relative).parent.mkdir(parents=True, exist_ok=True)
        snapshot_database(data / relative, destination / "data" / relative)
    files = {"backend/.env":"backend.env", "frontend/.env":"frontend.env",
             "docker-compose.yml":"docker-compose.yml", "docker-compose.searxng.yml":"docker-compose.searxng.yml",
             "frontend/nginx.conf":"nginx.conf"}
    require((source / "backend" / ".env").is_file(), "BACKEND_CONFIGURATION_MISSING")
    for relative, name in files.items():
        path = no_reparse(source / relative)
        if path.is_file():
            shutil.copy2(path, config / name)
    if (source / "searxng-config").exists():
        copy_tree(source / "searxng-config", config / "searxng-config")
    write_json(config / "runtime-environment.json", runtime)
    history = destination / "source"
    history.mkdir()
    if (source / ".git").exists():
        run(["git", "-C", str(source), "bundle", "create", str(history / "echo-v1.bundle"), "HEAD"])
        (history / "working-tree.patch").write_bytes(run(["git", "-C", str(source), "diff", "--binary", "HEAD"]))
        untracked = run(["git", "-C", str(source), "ls-files", "--others", "--exclude-standard", "-z"]).split(b"\0")
        for raw in filter(None, untracked):
            relative = raw.decode("utf-8")
            path = no_reparse(source / relative)
            require(path.is_relative_to(source) and path.is_file(), "SOURCE_FILE_REJECTED")
            target = history / "untracked" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    tools = history / "recovery-tools"
    tools.mkdir()
    for name in TOOLS:
        shutil.copy2(Path(__file__).parent / name, tools / name)
    (destination / "RECOVERY.md").write_text(
        "# Private Echo recovery snapshot\n\n"
        "Use the included source/recovery-tools/restore_echo_data.ps1 with an existing Python interpreter, "
        "-BackupPath pointing here, -SourceRoot pointing to the live/planned Echo checkout, "
        "and -DestinationPath pointing to a NEW isolated directory outside all checkouts/backups. "
        "Verification precedes copying. The command never overwrites live data; restored sessions are revoked, "
        "credential hashes and application records are retained. Read RESTORE_VERIFIED.json before any promotion.\n\n"
        "Promotion needs separate approval, stopped writers, a current safety snapshot and owner-only permissions "
        "on data/auth and configuration. Do not blindly copy runtime environment over newer configuration. "
        "Never print/share .env, databases, private files or credential hashes.\n\n"
        "source/echo-v1.bundle contains HEAD history only; working-tree.patch and untracked/ preserve private "
        "working changes separately. Included recovery-tools preserve this uncommitted tool version.\n\n"
        "Protection is owner-only filesystem access, not encryption. Keep an independently protected off-device "
        "copy for disk/device loss; do not assume another partition is independent. No automatic deletion.\n",
        encoding="utf-8")
    reports = {"echo":database_report(destination / "data" / "echo.db"),
               "auth":database_report(destination / "data" / "auth" / "credentials.sqlite3", True)}
    write_json(destination / "database-verification.json", reports)
    write_json(destination / "manifest.json", {"format":FORMAT, "complete":True,
               "created_at":datetime.now(UTC).isoformat(), "files":manifest_entries(destination)})
    return reports


def verify_backup(backup):
    backup = no_reparse(backup)
    manifest = read_json(backup / "manifest.json")
    require(manifest.get("format") in {FORMAT, "echo-backup-v1"}, "UNKNOWN_BACKUP_FORMAT")
    if manifest["format"] == FORMAT:
        require(manifest.get("complete") is True, "INCOMPLETE_BACKUP")
    expected = set()
    aliases = set()
    for entry in manifest["files"]:
        name = entry["path"]
        require(isinstance(name, str), "MANIFEST_PATH_REJECTED")
        parts = PurePosixPath(name)
        require(isinstance(name, str) and name and "\\" not in name and ":" not in name and
                not parts.is_absolute() and all(p not in {"", ".", ".."} for p in name.split("/")), "MANIFEST_PATH_REJECTED")
        require(os.path.normcase(name) not in aliases and name not in {"manifest.json", "RESTORE_VERIFIED.json"},
                "DUPLICATE_MANIFEST_PATH")
        aliases.add(os.path.normcase(name))
        expected.add(name)
        path = no_reparse(backup / name)
        require(path.is_relative_to(backup) and path.is_file(), "PAYLOAD_MISSING")
        require(isinstance(entry["bytes"], int) and entry["bytes"] >= 0 and
                re.fullmatch(r"[0-9a-fA-F]{64}", entry["sha256"]) is not None, "MANIFEST_ENTRY_INVALID")
        require(path.stat().st_size == entry["bytes"] and digest(path) == entry["sha256"].lower(), "PAYLOAD_HASH_MISMATCH")
    require("data/echo.db" in expected, "ESSENTIAL_DATA_MISSING")
    actual = {p.relative_to(backup).as_posix() for p in walk_files(backup)} - {"manifest.json"}
    # Task 01's non-payload verification/recovery notes were intentionally outside its manifest.
    allowed_notes = {"database-verification.json", "restore-verification.json", "RECOVERY.md"}
    require(actual == expected or (manifest["format"] == "echo-backup-v1" and actual - expected <= allowed_notes
                                  and expected <= actual), "UNMANIFESTED_PAYLOAD")
    reports = {"echo":database_report(backup / "data" / "echo.db")}
    if (backup / "data" / "auth" / "credentials.sqlite3").exists():
        reports["auth"] = database_report(backup / "data" / "auth" / "credentials.sqlite3", True)
    if manifest["format"] == FORMAT:
        require("auth" in reports and reports == read_json(backup / "database-verification.json"), "DATABASE_METADATA_MISMATCH")
    return manifest, reports


def backup(source, output, quiesce=False, writers_stopped=False):
    source = no_reparse(source)
    require((source / "backend" / "data").is_dir(), "DATA_DIRECTORY_MISSING")
    output = managed_root(output, source)
    with attempt_status(output), source_lock(source):
        backend = find_backend(source)
        info = backend.info() if backend else None
        runtime = dict(item.split("=", 1) for item in info["Config"].get("Env", []) if "=" in item) if info else None
        runtime = validate_storage(source, runtime)
        stage = private_directory(output / (".incomplete-" + uuid.uuid4().hex))
        with quiescent(backend, quiesce, writers_stopped):
            make_snapshot(source, stage, runtime)
            manifest, reports = verify_backup(stage)
        final = output / ("backup-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
        require(not final.exists(), "BACKUP_TARGET_EXISTS")
        stage.rename(final)
        result = {"status":"ok", "backup_path":str(final), "files":len(manifest["files"]),
                  "schema_version":reports["echo"]["schema_version"], "authentication_included":True,
                  "backend_resumed":bool(info and info["State"]["Running"]),
                  "finished_at":datetime.now(UTC).isoformat()}
        write_json(output / "last-success.json", result)
        write_json(output / "last-attempt.json", result)
        return result


def restore(backup_path, destination, source):
    source = no_reparse(source)
    backup_path = no_reparse(backup_path)
    excluded = [backup_path, Path(__file__).resolve().parent]
    if (backup_path.parent / ".echo-backup-root.json").is_file():
        excluded.append(backup_path.parent)
    destination = external_path(destination, source, excluded)
    require(not destination.exists(), "RESTORE_DESTINATION_EXISTS")
    manifest, reports = verify_backup(backup_path)  # Validate before creating any destination.
    destination.mkdir(parents=True, exist_ok=False, mode=0o700)
    secure(destination, True)
    for entry in manifest["files"]:
        target = destination / entry["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_path / entry["path"], target)
        require(digest(target) == entry["sha256"].lower(), "RESTORE_HASH_MISMATCH")
    require(database_report(destination / "data" / "echo.db") == reports["echo"], "RESTORE_RECORD_MISMATCH")
    revoked = 0
    if "auth" in reports:
        original = backup_path / "data" / "auth" / "credentials.sqlite3"
        restored = destination / "data" / "auth" / "credentials.sqlite3"
        with contextlib.closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as db:
            credential = db.execute("SELECT * FROM credential").fetchall()
        with contextlib.closing(sqlite3.connect(restored)) as db:
            require(db.execute("SELECT * FROM credential").fetchall() == credential, "RESTORE_CREDENTIAL_MISMATCH")
            revoked = db.execute("SELECT count(*) FROM session").fetchone()[0]
            db.execute("DELETE FROM session")
            require(db.execute("SELECT * FROM credential").fetchall() == credential, "RESTORE_CREDENTIAL_MISMATCH")
            db.commit()
        require(database_report(restored, True)["record_counts"]["session"] == 0, "SESSION_REVOCATION_FAILED")
    result = {"status":"ok", "isolated_destination":str(destination), "schema_version":reports["echo"]["schema_version"],
              "all_application_record_counts_match":True, "credentials_preserved":"auth" in reports,
              "restored_sessions_revoked":revoked, "live_data_overwritten":False}
    write_json(destination / "RESTORE_VERIFIED.json", result)
    return result


def stage_tools(source, output):
    source = no_reparse(source)
    output = managed_root(output, source)
    hashes = {name:digest(Path(__file__).parent / name) for name in TOOLS}
    version = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:16]
    folder = output / "automation" / version
    if not folder.exists():
        private_directory(folder)
        for name in TOOLS:
            shutil.copy2(Path(__file__).parent / name, folder / name)
        write_json(folder / "tool-hashes.json", hashes)
    require(all(digest(folder / n) == h for n, h in hashes.items()), "AUTOMATION_ARTIFACT_MISMATCH")
    return {"tools_path":str(folder), "version":version}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore", "stage-tools"])
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--quiesce-docker", action="store_true")
    parser.add_argument("--writers-stopped", action="store_true")
    args = parser.parse_args()
    try:
        if args.operation == "restore":
            require(args.backup is not None and args.destination is not None, "RESTORE_PATHS_REQUIRED")
            result = restore(args.backup, args.destination, args.source)
        else:
            require(args.output is not None, "OUTPUT_REQUIRED")
            result = (stage_tools(args.source, args.output) if args.operation == "stage-tools" else
                      backup(args.source, args.output, args.quiesce_docker, args.writers_stopped))
        print(json.dumps(result))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        code = str(error) if isinstance(error, RecoveryError) else "RECOVERY_OPERATION_FAILED"
        print(json.dumps({"status":"failed", "code":code, "error_type":type(error).__name__}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
