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
        result = ci.partition(self.backend, 2)
        self.assertEqual(result, ci.partition(self.backend, 2))
        flat = [file for shard in result["shards"] for file in shard]
        self.assertEqual(sorted(flat), result["files"])
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(result["shards"], [result["files"][i::2] for i in range(2)])
        self.assertIn("tests/nested/test_c.py", flat)

    def test_real_markers_do_not_change_master_allocation(self):
        self.file("tests/test_a.py", "pytestmark = 'real_embeddings'\ndef test_one(): pass\n")
        self.file("tests/test_b.py", "@pytest.mark.real_embeddings\ndef test_one(): pass\n")
        self.file("tests/test_c.py")
        result = ci.partition(self.backend, 2)
        self.assertEqual(result["shards"][0], ["tests/test_a.py", "tests/test_c.py"])
        self.assertEqual(result["needs_model"], [True, True])

    def test_new_parametrised_module_always_included(self):
        self.file("tests/test_new.py", "@pytest.mark.parametrize('x', range(100))\ndef test_new(x): pass\n")
        result = ci.partition(self.backend, 1)
        self.assertEqual(result["shards"], [["tests/test_new.py"]])

    def test_inserting_ordinary_module_moves_required_model_cache_with_tests(self):
        self.file("tests/test_b.py", "@pytest.mark.real_embeddings\ndef test_semantic(): pass\n")
        for name in ("c", "d", "e"):
            self.file(f"tests/test_{name}.py")
        before = ci.partition(self.backend, 2)
        self.assertEqual(before["needs_model"], [True, False])
        self.file("tests/test_a.py")
        after = ci.partition(self.backend, 2)
        self.assertEqual(after["needs_model"], [False, True])
        self.assertEqual(after["shards"], [after["files"][i::2] for i in range(2)])
        self.assertEqual(sorted(f for group in after["shards"] for f in group), after["files"])
        self.assertIn("tests/test_b.py", after["shards"][1])

    def test_invalid_inputs_fail_instead_of_silently_skipping(self):
        self.file("tests/test_a.py")
        for count in (True, 0, -1, 33, 1.0):
            with self.subTest(count=count), self.assertRaises(ValueError):
                ci.partition(self.backend, count)
        with self.assertRaises(ValueError):
            ci.partition(self.backend, 2)

    def test_syntax_failure_cannot_remove_module(self):
        self.file("tests/test_bad.py", "def broken(")
        self.assertEqual(ci.partition(self.backend, 1)["files"], ["tests/test_bad.py"])


class TimingTests(unittest.TestCase):
    def plugin(self):
        plugin = ci.FileTimings(["tests/test_a.py", "tests/test_empty.py"], 2)
        plugin.pytest_collection_finish(types.SimpleNamespace(items=[types.SimpleNamespace(nodeid="tests/test_a.py::test_x[PRIVATE]")]))
        return plugin

    def report(self, plugin, phase, duration=0.5, outcome="passed", **extra):
        plugin.pytest_runtest_logreport(types.SimpleNamespace(
            nodeid="tests/test_a.py::test_x[PRIVATE]", when=phase,
            duration=duration, outcome=outcome, **extra))

    def records(self, plugin, status=0):
        lines = []
        plugin.pytest_terminal_summary(types.SimpleNamespace(write_line=lines.append), status, None)
        self.assertNotIn("PRIVATE", str(lines))
        self.assertNotIn("sensitive captured output", str(lines))
        return [json.loads(line.removeprefix("ECHO_CI_FILE_TIMINGS ")) for line in lines]

    def test_all_phases_and_setup_skip_are_complete_without_payloads(self):
        plugin = self.plugin()
        self.report(plugin, "setup", 2.0, "skipped", capstdout="sensitive captured output")
        self.report(plugin, "teardown", 1.0)
        record, empty = self.records(plugin)
        self.assertEqual(record["total_seconds"], 3.0)
        self.assertEqual(record["phase_seconds"], {"setup": 2.0, "call": 0, "teardown": 1.0})
        self.assertEqual(record["outcomes"], {"passed": 1, "failed": 0, "skipped": 1})
        self.assertTrue(record["complete"])
        self.assertFalse(empty["complete"])

    def test_missing_duplicate_invalid_reports_and_interrupt_are_incomplete(self):
        plugin = self.plugin()
        self.report(plugin, "setup")
        self.assertFalse(self.records(plugin)[0]["complete"])
        self.report(plugin, "teardown")
        self.assertFalse(self.records(plugin)[0]["complete"])
        self.report(plugin, "call", outcome="failed")
        self.assertTrue(self.records(plugin, 1)[0]["complete"])
        self.assertFalse(self.records(plugin, 2)[0]["complete"])
        self.report(plugin, "call")
        self.assertFalse(self.records(plugin)[0]["complete"])
        for duration in (-1, float("nan"), float("inf"), True):
            plugin = self.plugin()
            self.report(plugin, "setup", duration)
            self.assertTrue(plugin.invalid)
        plugin = self.plugin()
        plugin.pytest_runtest_logreport(types.SimpleNamespace(nodeid="/private/path::x"))
        self.assertTrue(plugin.invalid)
        self.assertEqual(len(self.records(plugin)), 2)

    def test_real_pytest_hooks_on_isolated_synthetic_files(self):
        # No backend conftest, models or application imports; a genuine hook check.
        import pytest
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "empty.ini").write_text("[pytest]\n", encoding="utf-8")
            (root / "test_synthetic.py").write_text(
                "import pytest\n@pytest.mark.parametrize('x', [1, 2])\ndef test_ok(x): assert x > 0\n"
                "@pytest.mark.skip(reason='synthetic')\ndef test_skip(): pass\n"
                "def test_negative_control(): assert False\n", encoding="utf-8")
            plugin = ci.FileTimings(["test_synthetic.py"], 0)
            output = io.StringIO()
            previous = Path.cwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ, {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}), contextlib.redirect_stdout(output):
                    result = pytest.main(["-q", "-c", str(root / "empty.ini"), "--rootdir", str(root),
                                          "-p", "no:cacheprovider", "test_synthetic.py"], plugins=[plugin])
            finally:
                os.chdir(previous)
            self.assertEqual(result, 1)  # Never hide a failing test behind telemetry.
            records = [json.loads(line.split("ECHO_CI_FILE_TIMINGS ", 1)[1])
                       for line in output.getvalue().splitlines() if line.startswith("ECHO_CI_FILE_TIMINGS ")]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["collected"], 4)
            self.assertEqual(records[0]["reports"], 11)
            self.assertTrue(records[0]["complete"])
            self.assertEqual(records[0]["outcomes"]["failed"], 1)


class RepositoryTests(unittest.TestCase):
    def test_current_universe_and_all_real_modules_covered_once(self):
        backend = ci.ROOT / "backend"
        result = ci.partition(backend, 6)
        expected = sorted(p.relative_to(backend).as_posix() for p in (backend / "tests").rglob("test_*.py"))
        actual = [file for group in result["shards"] for file in group]
        self.assertEqual(sorted(actual), expected)
        self.assertEqual(len(actual), len(set(actual)))
        self.assertEqual(result["shards"], [expected[i::6] for i in range(6)])
        # New ordinary modules change stride positions. Cache ownership follows
        # current whole-file placement, never a frozen list of shard indices.
        marked = {file for file in expected
                  if "real_embeddings" in (backend / file).read_text(encoding="utf-8-sig")}
        self.assertTrue(marked, "Genuine embedding coverage must remain present")
        self.assertEqual(result["needs_model"],
                         [any(file in marked for file in expected[i::6]) for i in range(6)])

    def test_build_still_includes_same_typecheck(self):
        package = json.loads((ci.ROOT / "frontend/package.json").read_text())
        config = json.loads((ci.ROOT / "frontend/tsconfig.json").read_text())
        self.assertEqual(package["scripts"]["build"], "tsc -b && vite build")
        self.assertEqual(package["scripts"]["typecheck"], "tsc -b --noEmit")
        self.assertTrue(config["compilerOptions"]["noEmit"])

    def test_cli_offline_guard_and_exact_pytest_dispatch(self):
        result = ci.partition(ci.ROOT / "backend", 6)
        calls = []
        fake = types.SimpleNamespace(main=lambda args, **kwargs: calls.append((args, kwargs)) or 7)
        args = ["ci_backend.py", "--shard", "3", "--count", "6"]
        env = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "WEB_SEARCH_ENABLED": "false",
               "WIKI_SEARCH_ENABLED": "false", "RSS_SEARCH_ENABLED": "false", "CLOUD_FALLBACK_ENABLED": "false"}
        with patch("sys.argv", args), patch.dict("sys.modules", {"pytest": fake}), patch("os.chdir"), contextlib.redirect_stdout(io.StringIO()):
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
                ci.main()
            self.assertEqual(calls, [])
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(ci.main(), 7)
        self.assertEqual(calls[0][0], ["-q", "--durations=10", *result["shards"][3]])
        self.assertIsInstance(calls[0][1]["plugins"][0], ci.FileTimings)

    def test_dry_run_outputs_model_flag_without_pytest_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "github-output"
            fake = types.SimpleNamespace(main=lambda args: self.fail("dry-run cannot execute pytest"))
            with patch("sys.argv", ["ci_backend.py", "--shard", "1", "--dry-run"]), patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), patch.dict("sys.modules", {"pytest": fake}), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ci.main(), 0)
            self.assertEqual(output.read_text(), "needs_model=" + str(ci.partition(ci.ROOT / "backend", 6)["needs_model"][1]).lower() + "\n")


if __name__ == "__main__":
    unittest.main()
