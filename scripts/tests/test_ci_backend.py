"""Stdlib-only partition/dispatch regressions; never execute application tests."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("ci_backend", Path(__file__).parents[1] / "ci_backend.py")
ci = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci)


def profile(weights=None):
    return {"schema": 1, "weight_kind": "collected_test_count_not_runtime", "weights": weights or {}}


class PartitionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.backend = Path(self.temp.name)
        (self.backend / "tests" / "nested").mkdir(parents=True)

    def file(self, name, content="def test_one(): pass\n"):
        target = self.backend / name
        target.write_text(content, encoding="utf-8")

    def test_deterministic_complete_partition_and_unknown_files(self):
        for name in ("tests/test_a.py", "tests/test_b.py", "tests/nested/test_c.py"):
            self.file(name)
        self.file("tests/helper.py")
        result = ci.partition(self.backend, 2, profile({"tests/test_a.py": 20, "tests/deleted.py": 999}))
        self.assertEqual(result, ci.partition(self.backend, 2, profile({"tests/deleted.py": 999, "tests/test_a.py": 20})))
        flat = [file for shard in result["shards"] for file in shard]
        self.assertEqual(sorted(flat), result["files"])
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(result["estimated_case_loads"], [20, 2])
        self.assertIn("tests/nested/test_c.py", flat)

    def test_real_markers_always_share_cache_owning_shard(self):
        self.file("tests/test_a.py", "pytestmark = 'real_embeddings'\ndef test_one(): pass\n")
        self.file("tests/test_b.py", "@pytest.mark.real_embeddings\ndef test_one(): pass\n")
        self.file("tests/test_c.py")
        result = ci.partition(self.backend, 2, profile())
        self.assertEqual(result["shards"][0], ["tests/test_a.py", "tests/test_b.py"])
        self.assertEqual(result["needs_model"], [True, False])

    def test_missing_profile_entry_never_excludes_new_parametrised_module(self):
        self.file("tests/test_new.py", "@pytest.mark.parametrize('x', range(100))\ndef test_new(x): pass\n")
        result = ci.partition(self.backend, 1, profile())
        self.assertEqual(result["shards"], [["tests/test_new.py"]])
        self.assertEqual(result["estimated_case_loads"], [1])  # fallback is explicitly a proxy

    def test_invalid_inputs_fail_instead_of_silently_skipping(self):
        self.file("tests/test_a.py")
        for count in (True, 0, -1, 33, 1.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                ci.partition(self.backend, count, profile())
        for value in (0, -1, 100001, True, "1"):
            with self.subTest(weight=value), self.assertRaises(ValueError):
                ci.partition(self.backend, 1, profile({"tests/test_a.py": value}))
        with self.assertRaises(ValueError):
            ci.partition(self.backend, 2, profile())
        with self.assertRaises(ValueError):
            ci.partition(self.backend, 1, {"schema": 99})

    def test_syntax_failure_cannot_remove_module(self):
        self.file("tests/test_bad.py", "def broken(")
        with self.assertRaises(SyntaxError):
            ci.partition(self.backend, 1, profile())


class RepositoryTests(unittest.TestCase):
    def test_current_universe_and_all_real_modules_covered_once(self):
        backend = ci.ROOT / "backend"
        weights = json.loads(ci.PROFILE.read_text(encoding="utf-8"))
        result = ci.partition(backend, 6, weights)
        expected = sorted(p.relative_to(backend).as_posix() for p in (backend / "tests").rglob("test_*.py"))
        actual = [file for group in result["shards"] for file in group]
        self.assertEqual(sorted(actual), expected)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertEqual(result["needs_model"], [True, False, False, False, False, False])
        for file in result["semantic_files"]:
            self.assertIn(file, result["shards"][0])

    def test_build_still_includes_same_typecheck(self):
        package = json.loads((ci.ROOT / "frontend/package.json").read_text())
        config = json.loads((ci.ROOT / "frontend/tsconfig.json").read_text())
        self.assertEqual(package["scripts"]["build"], "tsc -b && vite build")
        self.assertEqual(package["scripts"]["typecheck"], "tsc -b --noEmit")
        self.assertTrue(config["compilerOptions"]["noEmit"])

    def test_cli_offline_guard_and_exact_pytest_dispatch(self):
        result = ci.partition(ci.ROOT / "backend", 6, json.loads(ci.PROFILE.read_text()))
        calls = []
        fake = types.SimpleNamespace(main=lambda args: calls.append(args) or 7)
        args = ["ci_backend.py", "--shard", "3", "--count", "6"]
        env = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "WEB_SEARCH_ENABLED": "false",
               "WIKI_SEARCH_ENABLED": "false", "RSS_SEARCH_ENABLED": "false", "CLOUD_FALLBACK_ENABLED": "false"}
        with patch("sys.argv", args), patch.dict("sys.modules", {"pytest": fake}), patch("os.chdir"), contextlib.redirect_stdout(io.StringIO()):
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
                ci.main()
            self.assertEqual(calls, [])
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(ci.main(), 7)
        self.assertEqual(calls, [["-q", "--durations=10", *result["shards"][3]]])

    def test_dry_run_outputs_model_flag_without_pytest_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "github-output"
            fake = types.SimpleNamespace(main=lambda args: self.fail("dry-run cannot execute pytest"))
            with patch("sys.argv", ["ci_backend.py", "--shard", "0", "--dry-run"]), patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), patch.dict("sys.modules", {"pytest": fake}), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ci.main(), 0)
            self.assertEqual(output.read_text(), "needs_model=true\n")


if __name__ == "__main__":
    unittest.main()
