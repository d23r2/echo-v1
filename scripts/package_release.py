"""Deterministic source-review packaging. No dependency installation or extraction."""

import argparse
import hashlib
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

CONTRACT = "echo-source-review/1"
MAX_FILES = 2500
MAX_FILE = 4 * 1024**2
MAX_TOTAL = 32 * 1024**2
EXACT = frozenset({
    "backend/requirements.txt", "backend/requirements-media.txt",
    "backend/Dockerfile", "backend/.dockerignore",
    "frontend/package.json", "frontend/package-lock.json", "frontend/index.html",
    "frontend/tsconfig.json", "frontend/tsconfig.app.json", "frontend/tsconfig.node.json",
    "frontend/vite.config.ts", "frontend/nginx.conf", "frontend/Dockerfile",
    "frontend/.dockerignore", "docker-compose.yml", ".github/workflows/ci.yml",
    ".github/workflows/package.yml", "scripts/package_release.py",
    "docs/release/CI_PACKAGING.md", "LICENSE", "LICENSE.txt", "LICENSE.md", "NOTICE",
})
REQUIRED = frozenset({"backend/app/main.py", "backend/requirements.txt",
                      "frontend/package.json", "frontend/package-lock.json"})
CLEARANCE = {
    "profile": "source-review-only-not-installable",
    "distribution": "HOLD-owner-and-licence-clearance-required",
    "media_binaries": "EXCLUDED-no-redistribution-clearance",
    "runtime_parity": "NOT_VERIFIED-no-models-dependencies-or-private-configuration",
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hex_value(value, length):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % length, value) is not None


def selected(name):
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
        return False
    parts = PurePosixPath(name).parts
    if not parts or name != "/".join(parts) or any(p in (".", "..") for p in parts):
        return False
    if name in EXACT:
        return True
    if any(p in {"data", "node_modules", "__pycache__", "dist", "logs", "private"}
           or p.startswith(".") for p in parts):
        return False
    return ((name.startswith("backend/app/") and name.endswith(".py")) or
            (name.startswith("frontend/src/") and
             PurePosixPath(name).suffix in {".ts", ".tsx", ".css"}))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def collect(repo, commit):
    require(hex_value(commit, 40), "FULL_COMMIT_REQUIRED")
    require(git(repo, "rev-parse", "--verify", commit + "^{commit}").decode().strip() == commit,
            "COMMIT_MISMATCH")
    tree = git(repo, "rev-parse", commit + "^{tree}").decode().strip()
    entries = []
    total = 0
    for line in git(repo, "ls-tree", "-rz", "--full-tree", commit).split(b"\0"):
        if not line:
            continue
        meta, raw_name = line.split(b"\t", 1)
        name = raw_name.decode("utf-8")
        if not selected(name):
            continue
        mode, kind, oid = meta.decode("ascii").split()
        require(mode in {"100644", "100755"} and kind == "blob", "NONREGULAR_SOURCE")
        size = int(git(repo, "cat-file", "-s", oid))
        total += size
        require(size <= MAX_FILE and total <= MAX_TOTAL and len(entries) < MAX_FILES,
                "SOURCE_LIMIT")
        data = git(repo, "cat-file", "blob", oid)
        require(len(data) == size, "BLOB_SIZE")
        data.decode("utf-8")  # This profile never includes opaque binary assets.
        entries.append((name, int(mode[-3:], 8), oid, data))
    entries.sort()
    require(REQUIRED <= {e[0] for e in entries}, "INCOMPLETE_SOURCE")
    return tree, entries


def assemble(repo, commit, output):
    tree, entries = collect(repo, commit)
    manifest = dict(contract=CONTRACT, source_commit=commit, source_tree=tree,
                    clearance=CLEARANCE, files=[dict(path=n, mode=m, git_blob=o,
                    size=len(b), sha256=sha(b)) for n, m, o, b in entries])
    output = Path(output)
    output.mkdir(parents=False, exist_ok=False)  # No overwrite or resume of unknown work.
    target = output / "echo-source-review.tar"
    try:
        with tarfile.open(target, "w", format=tarfile.USTAR_FORMAT) as archive:
            for name, mode, data in [("MANIFEST.json", 0o644, canonical(manifest))] + [
                    ("source/" + n, m, b) for n, m, _, b in entries]:
                info = tarfile.TarInfo(name)
                info.size, info.mode, info.mtime = len(data), mode, 0
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                archive.addfile(info, io.BytesIO(data))
        digest = sha(target.read_bytes())
        verify(target, digest, commit, tree)
        (output / "SHA256SUMS").write_bytes((digest + "  echo-source-review.tar\n").encode())
    except BaseException:
        # Preserve a failed output directory for inspection; never silently retry.
        raise
    return digest, tree


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def verify(target, expected_digest, expected_commit, expected_tree):
    require(hex_value(expected_digest, 64) and hex_value(expected_commit, 40)
            and hex_value(expected_tree, 40), "TRUSTED_IDENTITIES_REQUIRED")
    target = Path(target)
    require(not target.is_symlink() and target.stat().st_size <= MAX_TOTAL * 2, "ARCHIVE_LIMIT")
    raw = target.read_bytes()
    require(sha(raw) == expected_digest, "ARCHIVE_DIGEST")
    content, modes, total = {}, {}, 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive:
            require(member.isfile() and not member.pax_headers, "NONREGULAR_ARCHIVE")
            require(member.name not in content and len(content) <= MAX_FILES, "DUPLICATE_OR_LIMIT")
            require(member.uid == member.gid == member.mtime == 0 and
                    member.uname == member.gname == "" and member.mode in {0o644, 0o755},
                    "ARCHIVE_METADATA")
            total += member.size
            require(0 <= member.size <= MAX_FILE and total <= MAX_TOTAL + MAX_FILE,
                    "ARCHIVE_CONTENT_LIMIT")
            require(member.name == "MANIFEST.json" or
                    (member.name.startswith("source/") and selected(member.name[7:])), "ARCHIVE_PATH")
            content[member.name] = archive.extractfile(member).read()
            modes[member.name] = member.mode
    require("MANIFEST.json" in content, "MISSING_MANIFEST")
    manifest = json.loads(content.pop("MANIFEST.json"), object_pairs_hook=unique_object)
    require(type(manifest) is dict and set(manifest) == {
        "contract", "source_commit", "source_tree", "clearance", "files"}, "MANIFEST_SHAPE")
    require(manifest["contract"] == CONTRACT and manifest["source_commit"] == expected_commit
            and manifest["source_tree"] == expected_tree and manifest["clearance"] == CLEARANCE,
            "MANIFEST_IDENTITY")
    rows = manifest["files"]
    require(type(rows) is list and len(rows) <= MAX_FILES, "MANIFEST_LIMIT")
    names = []
    for row in rows:
        require(type(row) is dict and set(row) == {"path", "mode", "git_blob", "size", "sha256"},
                "FILE_SHAPE")
        name = row["path"]
        require(type(name) is str and selected(name), "FILE_PATH")
        data = content.get("source/" + name)
        require(data is not None and type(row["size"]) is int and len(data) == row["size"]
                and sha(data) == row["sha256"], "FILE_DIGEST")
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        require(blob == row["git_blob"] and type(row["mode"]) is int and
                row["mode"] == modes["source/" + name], "BLOB_PROVENANCE")
        names.append(name)
    require(names == sorted(set(names)) and REQUIRED <= set(names) and
            {"source/" + n for n in names} == set(content), "FILE_SET")
    return manifest


def check_ci(run, jobs, commit, repository):
    require(hex_value(commit, 40), "FULL_COMMIT_REQUIRED")
    require(run["head_sha"] == commit and run["conclusion"] == "success" and
            run["status"] == "completed" and run["name"] == "ECHO CI" and
            run["path"] == ".github/workflows/ci.yml" and
            run["event"] in {"push", "pull_request"} and
            run["repository"]["full_name"] == repository and
            run["repository"]["private"] is False, "CI_RUN_NOT_ELIGIBLE")
    expected = {f"Backend (offline shard {i})" for i in range(6)} | {
        "Frontend (test + typecheck + build + audit)",
        "Config validation (Compose + secret scanner)"}
    require(jobs["total_count"] == len(jobs["jobs"]) == 8 and
            {j["name"] for j in jobs["jobs"]} == expected, "CI_JOB_SET")
    # The workflow fetches /attempts/<run_attempt>/jobs, not the unfiltered jobs
    # endpoint. Some API job representations omit the redundant attempt field.
    require(type(run["run_attempt"]) is int and run["run_attempt"] > 0, "CI_ATTEMPT")
    require(all(j["status"] == "completed" and j["conclusion"] == "success" and
                j["head_sha"] == commit and j["run_id"] == run["id"] and
                j.get("run_attempt", run["run_attempt"]) == run["run_attempt"]
                for j in jobs["jobs"]), "CI_JOB_FAILED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--repo", type=Path, default=Path.cwd())
    build.add_argument("--commit", required=True)
    build.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--archive", type=Path, required=True)
    check.add_argument("--sha256", required=True)
    check.add_argument("--commit", required=True)
    check.add_argument("--tree", required=True)
    ci = commands.add_parser("check-ci")
    ci.add_argument("--run", type=Path, required=True)
    ci.add_argument("--jobs", type=Path, required=True)
    ci.add_argument("--commit", required=True)
    ci.add_argument("--repository", required=True)
    args = parser.parse_args()
    if args.command == "build":
        digest, tree = assemble(args.repo, args.commit, args.output)
        print(json.dumps(dict(sha256=digest, commit=args.commit, tree=tree, profile=CONTRACT)))
    elif args.command == "verify":
        verify(args.archive, args.sha256, args.commit, args.tree)
        print("Source-review package hashes verified; distribution remains HOLD.")
    else:
        check_ci(json.loads(args.run.read_bytes()), json.loads(args.jobs.read_bytes()),
                 args.commit, args.repository)
        print("Exact eight-job CI evidence verified.")


if __name__ == "__main__":
    main()
