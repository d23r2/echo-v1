"""Standard-library regressions; no server, model or external network required."""

import importlib.util
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("benchmark", Path(__file__).parents[1] / "benchmark_ollama.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.resident = []
        self.inventory = [{"name": "local:latest", "size": 1000}]
        self.fail = False
        self.counter = 0

    def request(self, base, path, payload=None):
        self.calls.append((path, payload))
        if path == "/api/tags":
            return {"models": self.inventory}
        if path == "/api/version":
            return {"version": "test"}
        if path == "/api/ps":
            return {"models": self.resident}
        if path == "/api/generate":
            self.resident = []
            return {}
        if self.fail:
            raise TimeoutError("private context must never enter report")
        self.resident = [{"name": payload["model"], "size": 2000, "size_vram": 2000, "context_length": 4096}]
        answer = bench.CASES[self.counter][2]
        self.counter += 1
        return {"message": {"content": json.dumps({"answer": answer})}, "eval_count": 2, "eval_duration": 1000000000}

    def run_bench(self, names=None):
        with patch.object(bench, "request", self.request), patch.object(bench, "memory_snapshot", return_value={}), redirect_stdout(io.StringIO()):
            return bench.run_benchmark("http://127.0.0.1:11434", names or ["local:latest"])

    def test_bounded_success_and_cleanup(self):
        report = self.run_bench()
        self.assertTrue(all(r["correct"] for r in report["runs"]))
        self.assertEqual(len(report["runs"]), 3)
        self.assertEqual(report["runs"][0]["tokens_per_second"], 2)
        self.assertNotIn("message", json.dumps(report))
        self.assertEqual(self.resident, [])
        for path, payload in self.calls:
            if path == "/api/chat":
                self.assertEqual(payload["options"]["num_predict"], 64)
                self.assertEqual(payload["options"]["num_ctx"], 4096)

    def test_failed_call_retains_safe_report_and_unloads(self):
        self.fail = True
        report = self.run_bench()
        self.assertEqual(report["errors"][0]["exception_class"], "TimeoutError")
        self.assertNotIn("private context", json.dumps(report))
        self.assertEqual(self.calls[-1][0], "/api/generate")

    def test_oversized_model_is_not_loaded(self):
        self.inventory[0]["size"] = 24 * 1024**3
        report = self.run_bench()
        self.assertEqual(report["skipped"][0]["reason"], "model_exceeds_admission_limit")
        self.assertFalse(any(p in {"/api/chat", "/api/generate"} for p, _ in self.calls))

    def test_later_failure_keeps_completed_measurements(self):
        original = self.request

        def fail_after_one(base, path, payload=None):
            if path == "/api/chat" and self.counter == 1:
                self.fail = True
            return original(base, path, payload)

        with patch.object(bench, "request", fail_after_one), patch.object(bench, "memory_snapshot", return_value={}), redirect_stdout(io.StringIO()):
            report = bench.run_benchmark("http://127.0.0.1:11434", ["local:latest"])
        self.assertEqual(len(report["runs"]), 1)
        self.assertTrue(report["runs"][0]["correct"])
        self.assertEqual(len(report["errors"]), 1)

    def test_missing_model_refused_before_inference(self):
        with self.assertRaises(ValueError):
            self.run_bench(["missing:latest"])
        self.assertFalse(any(p == "/api/chat" for p, _ in self.calls))

    def test_cloud_backed_models_refused(self):
        self.inventory[0]["remote_host"] = "cloud.invalid"
        with self.assertRaises(ValueError):
            self.run_bench()

    def test_existing_resident_is_not_interrupted(self):
        self.resident = [{"name": "other"}]
        with self.assertRaises(ValueError):
            self.run_bench()
        self.assertFalse(any(p == "/api/generate" for p, _ in self.calls))

    def test_nonlocal_urls_and_credentials_refused(self):
        for url in ["http://example.invalid", "http://127.0.0.1@evil.invalid", "http://user:pass@127.0.0.1",
                    "http://127.0.0.1/api", "https://example.invalid", "http://127.0.0.1?proxy=evil"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                bench.local_url(url)

    def test_redirect_is_refused(self):
        with self.assertRaises(ValueError):
            bench.NoRedirect().redirect_request(None, None, 302, "", {}, "http://example.invalid")


if __name__ == "__main__":
    unittest.main()
