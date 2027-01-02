"""Synthetic package provenance, privacy, tampering and CI-boundary regressions."""

import copy
import importlib.util
import io
import json
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("package_release", Path(__file__).parents[1] / "package_release.py")
pkg = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pkg)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "--quiet")
        self.git("config", "user.name", "Synthetic Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for name in pkg.REQUIRED:
            self.file(name, "synthetic source\n")
        self.file("backend/app/helper.py", "VALUE = 1\n")
        self.file("backend/data/private.txt", "never package\n")
        self.file("backend/.env", "never package\n")
        self.file("tasks/ACTIVE_TASK.md", "private checkpoint\n")
        self.file("frontend/src/.private.ts", "never package\n")
        self.file("frontend/node_modules/vendor.js", "never package\n")
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "Synthetic package fixture")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.tree = self.git("rev-parse", "HEAD^{tree}").strip()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode()

    def file(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode())

    def build(self, name="out"):
        out = self.root / name
        digest, tree = pkg.assemble(self.repo, self.commit, out)
        return out / "echo-source-review.tar", digest, tree

    def test_deterministic_and_git_snapshot_ignores_dirty_private_state(self):
        first, digest, tree = self.build()
        self.file("backend/app/helper.py", "changed working tree\n")
        self.file("backend/app/untracked.py", "never package\n")
        second, digest2, _ = self.build("second")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(digest, digest2)
        manifest = pkg.verify(first, digest, self.commit, tree)
        names = {row["path"] for row in manifest["files"]}
        self.assertEqual(names, pkg.REQUIRED | {"backend/app/helper.py"})
        self.assertEqual(manifest["clearance"], pkg.CLEARANCE)

    def test_no_existing_output_overwrite(self):
        archive, _, _ = self.build()
        before = archive.read_bytes()
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(archive.read_bytes(), before)

    def test_trusted_outer_hash_and_expected_source_are_mandatory(self):
        archive, digest, tree = self.build()
        for args in [("0" * 64, self.commit, tree), (digest, "1" * 40, tree),
                     (digest, self.commit, "2" * 40), (digest, "HEAD", tree)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                pkg.verify(archive, *args)

    def rewrite(self, change):
        archive, _, _ = self.build()
        with tarfile.open(archive) as stream:
            members = [(copy.copy(m), stream.extractfile(m).read()) for m in stream]
        change(members)
        target = self.root / "forged.tar"
        with tarfile.open(target, "w", format=tarfile.USTAR_FORMAT) as stream:
            for member, data in members:
                member.size = len(data)
                stream.addfile(member, io.BytesIO(data))
        return target, pkg.sha(target.read_bytes())

    def test_rehashed_changed_payload_rejected(self):
        archive, digest = self.rewrite(lambda rows: rows.append(
            (tarfile.TarInfo("source/backend/app/forged.py"), b"forged")))
        with self.assertRaises(ValueError):
            pkg.verify(archive, digest, self.commit, self.tree)

    def test_rehashed_wrong_manifest_digest_rejected(self):
        def change(rows):
            info, raw = rows[0]
            data = json.loads(raw)
            data["files"][0]["sha256"] = "0" * 64
            rows[0] = info, pkg.canonical(data)
        archive, digest = self.rewrite(change)
        with self.assertRaisesRegex(ValueError, "FILE_DIGEST"):
            pkg.verify(archive, digest, self.commit, self.tree)

    def test_duplicate_member_rejected(self):
        archive, digest = self.rewrite(lambda rows: rows.append(rows[1]))
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            pkg.verify(archive, digest, self.commit, self.tree)

    def test_traversal_and_links_rejected_without_extraction(self):
        for name, kind in [("source/../escape.py", tarfile.REGTYPE),
                           ("source/backend/app/link.py", tarfile.SYMTYPE)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "bad.tar"
                with tarfile.open(target, "w", format=tarfile.USTAR_FORMAT) as stream:
                    item = tarfile.TarInfo(name)
                    item.type, item.linkname = kind, "/outside"
                    stream.addfile(item, io.BytesIO(b""))
                with self.assertRaises(ValueError):
                    pkg.verify(target, pkg.sha(target.read_bytes()), self.commit, self.tree)
                self.assertEqual(list(Path(directory).iterdir()), [target])

    def test_tracked_symlink_denied(self):
        oid = self.git("hash-object", "-w", "backend/app/helper.py").strip()
        self.git("update-index", "--add", "--cacheinfo", "120000", oid, "backend/app/link.py")
        self.git("commit", "--quiet", "-m", "Synthetic link")
        self.commit = self.git("rev-parse", "HEAD").strip()
        with self.assertRaisesRegex(ValueError, "NONREGULAR_SOURCE"):
            self.build()

    def test_source_and_archive_limits_fail_closed(self):
        with patch.object(pkg, "MAX_FILE", 3), self.assertRaisesRegex(ValueError, "SOURCE_LIMIT"):
            self.build()
        self.assertFalse((self.root / "out").exists())
        archive, digest, tree = self.build()
        with patch.object(pkg, "MAX_TOTAL", 1), self.assertRaisesRegex(ValueError, "ARCHIVE_LIMIT"):
            pkg.verify(archive, digest, self.commit, tree)

    def test_clearance_cannot_be_forged_by_rehashing(self):
        def change(rows):
            info, raw = rows[0]
            data = json.loads(raw)
            data["clearance"]["distribution"] = "APPROVED"
            rows[0] = info, pkg.canonical(data)
        archive, digest = self.rewrite(change)
        with self.assertRaisesRegex(ValueError, "MANIFEST_IDENTITY"):
            pkg.verify(archive, digest, self.commit, self.tree)

    def test_path_allowlist_boundaries(self):
        for path in ["backend/app/../data/a.py", "/backend/app/a.py", "backend/app//a.py",
                     "backend/app/.env", "backend/app/a.dll", "frontend/src/private/a.ts",
                     "backend/app/__pycache__/a.py", "backend/app/data/a.py", "frontend/src/a.ts/../b.ts"]:
            with self.subTest(path=path):
                self.assertFalse(pkg.selected(path))


class CIEvidenceTests(unittest.TestCase):
    def evidence(self):
        commit = "a" * 40
        run = dict(head_sha=commit, conclusion="success", status="completed", name="ECHO CI",
                   path=".github/workflows/ci.yml", event="pull_request", id=123, run_attempt=2,
                   repository=dict(full_name="example/project", private=False))
        names = [f"Backend (offline shard {i})" for i in range(6)] + [
            "Frontend (test + typecheck + build + audit)",
            "Config validation (Compose + secret scanner)"]
        jobs = dict(total_count=8, jobs=[dict(name=n, status="completed", conclusion="success",
                    head_sha=commit, run_id=123, run_attempt=2) for n in names])
        return run, jobs, commit

    def test_exact_eight_jobs_accepted(self):
        run, jobs, commit = self.evidence()
        pkg.check_ci(run, jobs, commit, "example/project")

    def test_attempt_specific_endpoint_jobs_may_omit_redundant_field(self):
        run, jobs, commit = self.evidence()
        for job in jobs["jobs"]:
            del job["run_attempt"]
        pkg.check_ci(run, jobs, commit, "example/project")

    def test_failed_missing_duplicate_wrong_commit_or_attempt_denied(self):
        for problem in ["failed", "missing", "duplicate", "wrong_commit", "old_attempt", "other_run"]:
            run, jobs, commit = self.evidence()
            if problem == "failed":
                jobs["jobs"][0]["conclusion"] = "failure"
            elif problem == "missing":
                jobs["jobs"].pop()
            elif problem == "duplicate":
                jobs["jobs"][1] = jobs["jobs"][0]
            elif problem == "wrong_commit":
                jobs["jobs"][0]["head_sha"] = "b" * 40
            elif problem == "old_attempt":
                jobs["jobs"][0]["run_attempt"] = 1
            else:
                jobs["jobs"][0]["run_id"] = 456
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                pkg.check_ci(run, jobs, commit, "example/project")

    def test_unrelated_or_private_run_denied(self):
        for key, value in [("head_sha", "b" * 40), ("name", "other"),
                           ("path", ".github/workflows/untrusted.yml"), ("conclusion", "failure")]:
            run, jobs, commit = self.evidence()
            run[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                pkg.check_ci(run, jobs, commit, "example/project")
        run, jobs, commit = self.evidence()
        run["repository"]["private"] = True
        with self.assertRaises(ValueError):
            pkg.check_ci(run, jobs, commit, "example/project")


if __name__ == "__main__":
    unittest.main()
