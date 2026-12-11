"""Bounded metadata-only adapter over owner-registered maintenance repositories.

No source text, broad listings, command arguments, registration or activation.
Fresh authority and selected-state verification apply to recovered receipts too.
"""

import fnmatch
import hashlib
import json
import re
import stat
import unicodedata
from pathlib import Path

from app.models import ApprovedRepository
from app.providers.base import check_execution_deadline
from app.services import calculation_receipts as receipts
from app.services import maintenance_code_access as access
from app.services import permission_center

CONTRACT = "repository-inspection/1"
MAX_BYTES = 16384
_PRIVATE_PARTS = {".git", ".venv", "node_modules", "data", "chroma", "attachments", "exports", "logs"}
_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".txt", ".toml", ".yml", ".yaml", ".css", ".html"}


class InspectionFailure(ValueError):
    def __init__(self):
        super().__init__("Repository inspection denied or selected state changed.")


def _digest(value):
    return hashlib.sha256(receipts.canonical(value)).hexdigest()


def source_fingerprint():
    sources = {}
    for name in ("repository_inspection.py", "maintenance_code_access.py",
                 "self_modification_governance.py", "calculation_receipts.py"):
        data = Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")
        sources[name] = hashlib.sha256(data).hexdigest()
    return _digest({"contract": CONTRACT, "sources": sources})


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InspectionFailure()
        result[key] = value
    return result


def _parse(request):
    if (type(request) is not dict or set(request) != {"inspection_json"}
            or type(request["inspection_json"]) is not str):
        raise InspectionFailure()
    raw = request["inspection_json"]
    if len(raw) > MAX_BYTES or len(raw.encode("utf-8")) > MAX_BYTES:
        raise InspectionFailure()
    data = json.loads(raw, object_pairs_hook=_object)
    if type(data) is not dict or data.get("mode") not in {"scope", "files"}:
        raise InspectionFailure()
    keys = {"mode", "repository_id"}
    if data["mode"] == "files":
        keys |= {"expected_head", "approval_sha256", "paths"}
    if set(data) != keys or type(data["repository_id"]) is not str:
        raise InspectionFailure()
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", data["repository_id"]) is None:
        raise InspectionFailure()
    if data["mode"] == "files":
        for key, count in (("expected_head", 40), ("approval_sha256", 64)):
            if type(data[key]) is not str or re.fullmatch("[a-f0-9]{" + str(count) + "}", data[key]) is None:
                raise InspectionFailure()
        paths = data["paths"]
        if type(paths) is not list or not 1 <= len(paths) <= 16:
            raise InspectionFailure()
        for path in paths:
            if (type(path) is not str or not 1 <= len(path) <= 200 or path != path.strip()
                    or any(unicodedata.category(c).startswith("C") for c in path)
                    or "\\" in path or ":" in path or path.startswith("/")
                    or any(p in {"", ".", ".."} or p.endswith((".", " ")) for p in path.split("/"))):
                raise InspectionFailure()
        if len({p.casefold() for p in paths}) != len(paths):
            raise InspectionFailure()
    return data


def _authority(db, repository_id):
    db.expire_all()
    repo = db.get(ApprovedRepository, repository_id)
    if repo is None:
        raise InspectionFailure()
    access._check_mode(repo)
    for key in ("supervised_maintenance_read_code", "file_read"):
        if not permission_center.check(db, key).allowed:
            raise InspectionFailure()
    root = Path(repo.root_path_reference).resolve(strict=True)
    # Hardcoded metadata-only Git calls through the existing read-only boundary.
    check_execution_deadline()
    top = access._run_git_readonly(repo, ["rev-parse", "--show-toplevel"]).strip()
    if Path(top).resolve() != root:
        raise InspectionFailure()
    check_execution_deadline()
    branch = access._run_git_readonly(repo, ["symbolic-ref", "--short", "HEAD"]).strip()
    check_execution_deadline()
    head = access.calculate_repository_snapshot(repo)
    if len(branch) > 128 or branch not in repo.approved_branches or re.fullmatch(r"[a-f0-9]{40}", head) is None:
        raise InspectionFailure()
    settings = access.get_settings()
    policy = {"repository_id": repo.id, "root_sha256": _digest(str(root)), "fingerprint": repo.fingerprint,
              "branches": repo.approved_branches, "read_paths": repo.permitted_read_paths,
              "blocked_patterns": repo.blocked_file_patterns, "mode": repo.capability_mode,
              "enabled": repo.enabled, "read_limit": settings.supervised_maintenance_max_read_bytes}
    return repo, {"head": head, "branch": branch, "approval_sha256": _digest(policy)}


def _path(repo, name):
    root = Path(repo.root_path_reference).resolve(strict=True)
    parts = name.split("/")
    if (any(p.casefold() in _PRIVATE_PARTS or p.casefold().startswith(".env") for p in parts)
            or Path(name).suffix.casefold() not in _SUFFIXES):
        raise InspectionFailure()
    for pattern in repo.blocked_file_patterns:
        if fnmatch.fnmatchcase(name.casefold(), pattern.casefold()) or fnmatch.fnmatchcase(parts[-1].casefold(), pattern.casefold()):
            raise InspectionFailure()
    current = root
    for part in parts:
        current = current / part
        st = current.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise InspectionFailure()
    return access._validate_and_resolve(repo, name)


def _file(repo, name):
    check_execution_deadline()
    path = _path(repo, name)
    before = path.stat()
    content = access.read_repository_file(repo, name, max_bytes=MAX_BYTES)
    after = _path(repo, name).stat()
    check_execution_deadline()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
        raise InspectionFailure()
    filename = Path(name).name
    kind = "test_candidate" if filename.startswith("test_") or ".test." in filename or ".spec." in filename else "source"
    if filename in {"requirements.txt", "package.json", "package-lock.json", "pyproject.toml"}:
        kind = "dependency_manifest"
    if Path(name).suffix.casefold() == ".md":
        kind = "documentation"
    return {"path": name, "sha256": content.sha256, "size_bytes": after.st_size,
            "line_count": len(content.content.splitlines()), "kind": kind}


def _inspect(db, request, revision):
    if revision != source_fingerprint():
        raise InspectionFailure()
    data = _parse(request)
    repo, state = _authority(db, data["repository_id"])
    if data["mode"] == "files" and (data["expected_head"] != state["head"]
                                    or data["approval_sha256"] != state["approval_sha256"]):
        raise InspectionFailure()
    files = [_file(repo, name) for name in sorted(data.get("paths", []))]
    # Recheck authority, HEAD and policy after reads before claiming completion.
    _, final = _authority(db, repo.id)
    if final != state:
        raise InspectionFailure()
    core = {"contract": CONTRACT, "mode": data["mode"], "repository_id": repo.id, **state,
            "input_sha256": _digest({"contract": CONTRACT, "request": request}),
            "implementation_revision": revision, "files": files,
            "scope": "Selected-file metadata only; contents untrusted, no test or dependency execution"}
    return {**core, "receipt_sha256": _digest(core)}


def inspect(db, request, *, expected_revision):
    try:
        return _inspect(db, request, expected_revision)
    except Exception:  # noqa: BLE001 -- no raw path/content/database errors escape
        raise InspectionFailure() from None


def verify(db, request, output, *, expected_revision):
    try:
        return (db is not None and type(output) is dict
                and receipts.canonical(output) == receipts.canonical(inspect(db, request, expected_revision=expected_revision)))
    except (ValueError, TypeError, RecursionError):
        return False
