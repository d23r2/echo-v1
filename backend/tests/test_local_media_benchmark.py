"""Native ASR accounting regressions; synthetic stubs, no optional media installs."""

import importlib.util
from pathlib import Path

import pytest

from app.providers.base import DispatchBlocked, execution_scope

spec = importlib.util.spec_from_file_location(
    "media_benchmark", Path(__file__).resolve().parents[2] / "scripts" / "benchmark_local_media.py"
)
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


class Native:
    compute_type = "synthetic"

    def __init__(self):
        self.calls = []

    def encode(self):
        self.calls.append("encode")
        return "encoded"

    def generate(self):
        self.calls.append("generate")
        return "generated"

    detect_language = encode
    align = encode


@pytest.mark.parametrize("limit", [0, 1, 2])
def test_native_calls_cannot_exceed_shared_pre_dispatch_limit(limit):
    native = Native()
    model = benchmark.AccountedNative(native)
    with execution_scope(max_calls=limit) as state:
        for _ in range(limit):
            model.generate()
        with pytest.raises(DispatchBlocked):
            model.generate()
    assert len(native.calls) == len(state.attempts) == limit
    assert all(event["operation"] == "generate" for event in state.attempts)


@pytest.mark.parametrize("operation", ["encode", "generate", "detect_language", "align"])
def test_every_native_inference_entry_is_counted(operation):
    native = Native()
    with execution_scope(max_calls=1) as state:
        getattr(benchmark.AccountedNative(native), operation)()
    assert len(native.calls) == len(state.attempts) == 1
    assert state.attempts[0]["operation"] == operation
    assert state.attempts[0]["outcome"] == "completed"


def test_native_failure_is_not_reported_as_success():
    class Broken(Native):
        def generate(self):
            raise RuntimeError("synthetic failure")

    with execution_scope(max_calls=1) as state, pytest.raises(RuntimeError):
        benchmark.AccountedNative(Broken()).generate()
    assert len(state.attempts) == 1
    assert state.attempts[0]["outcome"] == "failed_unknown"


def test_capability_attribute_reads_do_not_claim_inference():
    with execution_scope() as state:
        assert benchmark.AccountedNative(Native()).compute_type == "synthetic"
    assert not state.attempts


def test_existing_benchmark_evidence_prevents_another_run(tmp_path):
    (tmp_path / "benchmark-generate-results.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Preserve prior"):
        benchmark.main(tmp_path)
