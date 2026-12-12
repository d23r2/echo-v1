"""Deterministic whole-file CI partition; never filters tests or changes markers.

Weights are recorded collected case counts, NOT per-file runtime measurements.
Unknown files remain included. Real-embedding modules share one cache-owning
shard; every selected file still runs with the unchanged offline pytest policy.
"""
import argparse
import ast
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "scripts" / "ci_backend_timings.json"


def partition(backend, count, profile):
    if type(count) is not int or not 1 <= count <= 32:
        raise ValueError("Invalid shard count")
    files = sorted(p.relative_to(backend).as_posix() for p in (backend / "tests").rglob("test_*.py"))
    if len(files) < count or len(files) != len(set(files)):
        raise ValueError("Empty or duplicate shard universe")
    if (profile.get("schema") != 1 or profile.get("weight_kind") != "collected_test_count_not_runtime"
            or type(profile.get("weights")) is not dict):
        raise ValueError("Invalid shard weight profile")
    if any(type(v) is not int or not 1 <= v <= 100000 for v in profile["weights"].values()):
        raise ValueError("Invalid case weight")
    weights, semantic = {}, []
    for file in files:
        text = (backend / file).read_text(encoding="utf-8-sig")
        if file in profile["weights"]:
            weights[file] = profile["weights"][file]
        else:
            tree = ast.parse(text)
            weights[file] = max(1, sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                                       and n.name.startswith("test_") for n in ast.walk(tree)))
        # Conservative textual check also covers module pytestmark, param marks,
        # marker lookup strings and comments. False positives only restore cache.
        if "real_embeddings" in text:
            semantic.append(file)
    shards = [[] for _ in range(count)]
    loads = [0] * count
    for file in semantic:
        shards[0].append(file)
        loads[0] += weights[file]
    for file in sorted(set(files) - set(semantic), key=lambda f: (-weights[f], f)):
        target = min(range(count), key=lambda i: (loads[i], len(shards[i]), i))
        shards[target].append(file)
        loads[target] += weights[file]
    shards = [sorted(group) for group in shards]
    if any(not group for group in shards) or sorted(f for group in shards for f in group) != files:
        raise ValueError("Incomplete or empty partition")
    return {"files": files, "shards": shards, "estimated_case_loads": loads,
            "semantic_files": semantic, "needs_model": [bool(set(s) & set(semantic)) for s in shards]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, required=True)
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.shard < args.count:
        parser.error("Invalid shard index")
    backend = ROOT / "backend"
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    result = partition(backend, args.count, profile)
    selected = result["shards"][args.shard]
    needs_model = str(result["needs_model"][args.shard]).lower()
    print(json.dumps({"shard": args.shard, "count": args.count, "files": selected,
                      "needs_model": result["needs_model"][args.shard],
                      "estimated_cases": result["estimated_case_loads"][args.shard]}), flush=True)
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
    return pytest.main(["-q", "--durations=10", *selected])


if __name__ == "__main__":
    raise SystemExit(main())
