"""Master-compatible whole-file shards with metadata-only phase timing logs."""
import argparse
import json
import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def partition(backend, count):
    if type(count) is not int or not 1 <= count <= 32:
        raise ValueError("Invalid shard count")
    files = sorted(p.relative_to(backend).as_posix() for p in (backend / "tests").rglob("test_*.py"))
    if len(files) < count or len(files) != len(set(files)):
        raise ValueError("Empty or duplicate shard universe")
    # Preserve master's exact allocation, including all newly added modules.
    shards = [files[index::count] for index in range(count)]
    # Conservative detection: false positives only restore an unnecessary cache.
    semantic = [file for file in files if "real_embeddings" in
                (backend / file).read_text(encoding="utf-8-sig")]
    return {"files": files, "shards": shards, "semantic_files": semantic,
            "needs_model": [bool(set(group) & set(semantic)) for group in shards]}


class FileTimings:
    """Aggregate all phases, never captured output, errors or parameter/node IDs.

    Completeness means every collected item produced setup and teardown reports;
    skipped/failed setup legitimately has no call. Collection failure, interruption
    or invalid/duplicate reports makes the data incomplete, never a passing test.
    Wall time outside runtest reports (collection/session hooks) is not attributed.
    """

    def __init__(self, files, shard):
        self.shard = shard
        self.items = {file: set() for file in files}
        self.reports = {file: {} for file in files}
        self.invalid = False

    def pytest_collection_finish(self, session):
        for item in session.items:
            file = item.nodeid.split("::", 1)[0]
            if file not in self.items or item.nodeid in self.items[file]:
                self.invalid = True
            else:
                self.items[file].add(item.nodeid)

    def pytest_runtest_logreport(self, report):
        file = report.nodeid.split("::", 1)[0]
        if (file not in self.items or report.nodeid not in self.items[file]
                or report.when not in ("setup", "call", "teardown")
                or report.outcome not in ("passed", "failed", "skipped")
                or type(report.duration) not in (int, float)
                or not math.isfinite(report.duration) or report.duration < 0):
            self.invalid = True
            return
        key = (report.nodeid, report.when)
        if key in self.reports[file]:
            self.invalid = True
            return
        self.reports[file][key] = (report.duration, report.outcome)

    def pytest_terminal_summary(self, terminalreporter, exitstatus, config):
        for file, items in self.items.items():
            reports = self.reports[file]
            phases = {phase: sum(duration for (_, when), (duration, _) in reports.items()
                                 if when == phase) for phase in ("setup", "call", "teardown")}
            complete = (not self.invalid and exitstatus in (0, 1) and bool(items)
                        and all((node, phase) in reports for node in items
                                for phase in ("setup", "teardown"))
                        and all((node, "call") in reports for node in items
                                if reports.get((node, "setup"), (0, ""))[1] == "passed"))
            record = {"schema": 1, "shard": self.shard, "file": file,
                      "collected": len(items), "phase_seconds": phases,
                      "total_seconds": sum(phases.values()), "reports": len(reports),
                      "outcomes": {outcome: sum(value[1] == outcome for value in reports.values())
                                   for outcome in ("passed", "failed", "skipped")},
                      "complete": complete, "exitstatus": int(exitstatus)}
            terminalreporter.write_line("ECHO_CI_FILE_TIMINGS " + json.dumps(record, sort_keys=True, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, required=True)
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.shard < args.count:
        parser.error("Invalid shard index")
    backend = ROOT / "backend"
    result = partition(backend, args.count)
    selected = result["shards"][args.shard]
    needs_model = str(result["needs_model"][args.shard]).lower()
    print(json.dumps({"shard": args.shard, "count": args.count, "files": selected,
                      "needs_model": result["needs_model"][args.shard]}), flush=True)
    if args.dry_run:
        if os.environ.get("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
                handle.write(f"needs_model={needs_model}\n")
        return 0
    required = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "WEB_SEARCH_ENABLED": "false", "WIKI_SEARCH_ENABLED": "false", "RSS_SEARCH_ENABLED": "false",
                "CLOUD_FALLBACK_ENABLED": "false"}
    if any(os.environ.get(k) != v for k, v in required.items()):
        raise ValueError("Offline test policy is required")
    os.chdir(backend)
    import pytest
    return pytest.main(["-q", "--durations=10", *selected], plugins=[FileTimings(selected, args.shard)])


if __name__ == "__main__":
    raise SystemExit(main())
