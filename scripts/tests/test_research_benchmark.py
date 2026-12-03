"""Offline acceptance checks; no backend/model/network is started here."""

import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("research_benchmark", Path(__file__).resolve().parents[1] / "research_benchmark.py")
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


def snapshot():
    records = []
    for index in range(5):
        records.extend([
            {"id": f"s{index}", "kind": "source", "data": {"identifier": f"2401.1234{index}v1"}},
            {"id": f"e{index}", "kind": "evidence", "data": {"source_id": f"s{index}",
             "relation": "contradicts" if index == 4 else "supports"}},
        ])
    records.append({"id": "j", "kind": "judgment", "data": {}})
    return {"records": records, "review_current": True}


class BenchmarkAcceptanceTests(unittest.TestCase):
    def test_all_five_sources_have_traceable_evidence_and_review(self):
        benchmark.acceptance(snapshot())

    def test_repeated_versions_do_not_count_as_independent_papers(self):
        value = snapshot()
        value["records"][2]["data"]["identifier"] = "2401.12340v2"
        with self.assertRaises(ValueError):
            benchmark.acceptance(value)

    def test_missing_evidence_contradiction_or_review_fails(self):
        for change in ("evidence", "contradiction", "review"):
            with self.subTest(change=change):
                value = snapshot()
                if change == "evidence":
                    value["records"] = [r for r in value["records"] if r["id"] != "e0"]
                elif change == "contradiction":
                    value["records"][-2]["data"]["relation"] = "qualifies"
                else:
                    value["review_current"] = False
                with self.assertRaises(ValueError):
                    benchmark.acceptance(value)


if __name__ == "__main__":
    unittest.main()
