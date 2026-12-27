"""Host resource observations are not permissions or model-dispatch grants."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.providers.base import execution_scope
from app.services import host_resources as host
from app.services import local_media

SESSION = "a" * 32


@pytest.fixture
def sample(tmp_path, monkeypatch):
    path = tmp_path / "snapshot.json"
    clock = {"wall": 100_000, "mono": 50_000}
    monkeypatch.setattr(host.time, "time_ns", lambda: clock["wall"] * 1_000_000)
    monkeypatch.setattr(host.time, "monotonic_ns", lambda: clock["mono"] * 1_000_000)
    monkeypatch.setattr(host, "_last", None)
    monkeypatch.setattr(host, "_read_only_mount", lambda _: True)
    settings = SimpleNamespace(host_resource_required=True, host_resource_snapshot_path=str(path),
                               host_resource_publisher_session=SESSION)
    value = dict(version=1, publisher_session=SESSION, publisher_pid=123, sequence=1,
                 observed_unix_ms=100_000, uptime_ms=200_000,
                 available_bytes=8 * 1024**3, total_bytes=16 * 1024**3)

    def write(**changes):
        value.update(changes)
        path.write_text(json.dumps(value), encoding="utf-8")

    write()
    return path, clock, settings, write


def test_fresh_host_low_guest_high_cannot_admit(sample, monkeypatch):
    _, _, settings, write = sample
    write(available_bytes=4095 * 1048576)
    result = host.apply_host_boundary({"available_mib": 8000}, settings=settings)
    assert result["available_mib"] == 4095
    monkeypatch.setattr(local_media, "memory_sample", lambda: result)
    with pytest.raises(local_media.MediaUnavailable, match="4096"):
        local_media.require_media_memory("synthetic")


def test_guest_low_host_high_remains_denied(sample):
    _, _, settings, _ = sample
    assert host.apply_host_boundary({"available_mib": 1000}, settings=settings)["available_mib"] == 1000


def test_fresh_measurement_never_raises_existing_floor_or_grants_budget(sample):
    _, _, settings, _ = sample
    with execution_scope(max_calls=1) as state:
        before = state.max_calls, state.deadline, state.stop_revision
        for _ in range(2):
            assert host.apply_host_boundary({"available_mib": 5000}, settings=settings)["available_mib"] == 5000
        assert not state.attempts and (state.max_calls, state.deadline, state.stop_revision) == before


@pytest.mark.parametrize("age", [2001, -501])
def test_stale_or_future_denied(sample, age):
    _, clock, settings, _ = sample
    clock["wall"] += age
    with pytest.raises(host.HostResourceUnavailable, match="STALE_OR_FUTURE"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_monotonic_expiry_cannot_be_extended_by_clock_rollback(sample):
    _, clock, settings, _ = sample
    host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    clock["mono"] += 2001
    with pytest.raises(host.HostResourceUnavailable, match="STALE_MONOTONIC"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


@pytest.mark.parametrize("change", [dict(sequence=0), dict(uptime_ms=199_999), dict(publisher_pid=124),
                                     dict(observed_unix_ms=99_999)],
                         ids=["sequence", "boot-uptime", "publisher-process", "wall-rollback"])
def test_observation_rollback_denied(sample, change):
    _, _, settings, write = sample
    write(sequence=2)
    host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    if "sequence" not in change:
        change = {**change, "sequence": 3}
    else:
        change = {"sequence": 1}
    write(**change)
    with pytest.raises(host.HostResourceUnavailable, match="ROLLBACK"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_altered_same_sequence_is_not_accepted(sample):
    _, _, settings, write = sample
    host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    write(available_bytes=7 * 1024**3)
    with pytest.raises(host.HostResourceUnavailable, match="ALTERED_SEQUENCE"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_new_publisher_session_requires_explicit_operator_binding(sample):
    _, _, settings, write = sample
    write(publisher_session="b" * 32)
    with pytest.raises(host.HostResourceUnavailable, match="SESSION_MISMATCH"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


@pytest.mark.parametrize("change", [dict(version=2), dict(available_bytes=-1), dict(available_bytes=17*1024**3),
                                     dict(total_bytes=True), dict(sequence=True), dict(extra="ignored?"),
                                     dict(publisher_pid=0), dict(available_bytes=float("nan"))],
                         ids=["version", "negative", "above-total", "bool-total", "bool-sequence", "extra", "pid", "nan"])
def test_invalid_schema_fails_closed(sample, change):
    _, _, settings, write = sample
    write(**change)
    with pytest.raises(host.HostResourceUnavailable):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


@pytest.mark.parametrize("body", ["{", "{}", "[]", "x" * 2049,
                                  '{"version":1,"version":1}'],
                         ids=["malformed", "empty", "array", "oversized", "duplicate"])
def test_bad_document_fails_closed(sample, body):
    path, _, settings, _ = sample
    path.write_text(body)
    with pytest.raises(host.HostResourceUnavailable):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_writable_source_rejected_even_with_expected_session(sample, monkeypatch):
    _, _, settings, _ = sample
    monkeypatch.setattr(host, "_read_only_mount", lambda _: False)
    with pytest.raises(host.HostResourceUnavailable, match="WRITABLE_SOURCE"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_readonly_check_uses_open_descriptor(monkeypatch):
    seen = []
    monkeypatch.setattr(host.os, "fstatvfs", lambda fd: (seen.append(fd) or SimpleNamespace(f_flag=1)), raising=False)
    monkeypatch.setattr(host.os, "ST_RDONLY", 1, raising=False)
    assert host._read_only_mount(42)
    assert seen == [42]


def test_missing_source_and_missing_session_are_not_guest_fallbacks(sample):
    path, _, settings, _ = sample
    path.unlink()
    with pytest.raises(host.HostResourceUnavailable):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    settings.host_resource_snapshot_path = None
    with pytest.raises(host.HostResourceUnavailable, match="MISSING_SOURCE"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    settings.host_resource_snapshot_path = str(path)
    settings.host_resource_publisher_session = None
    with pytest.raises(host.HostResourceUnavailable, match="SESSION_CONFIG"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_detected_guest_cannot_disable_requirement(sample, monkeypatch):
    _, _, settings, _ = sample
    settings.host_resource_required = False
    settings.host_resource_snapshot_path = None
    monkeypatch.setattr(host, "guest_requires_host", lambda: True)
    with pytest.raises(host.HostResourceUnavailable, match="MISSING_SOURCE"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


def test_native_environment_keeps_existing_sample(sample, monkeypatch):
    _, _, settings, _ = sample
    settings.host_resource_required = False
    monkeypatch.setattr(host, "guest_requires_host", lambda: False)
    guest = {"available_mib": 1000}
    assert host.apply_host_boundary(guest, settings=settings) is guest


def test_symlink_or_relative_path_rejected(sample, monkeypatch):
    _, _, settings, _ = sample
    settings.host_resource_snapshot_path = "relative.json"
    with pytest.raises(host.HostResourceUnavailable, match="UNTRUSTED_PATH"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)
    settings.host_resource_snapshot_path = sample[0].as_posix()
    monkeypatch.setattr(Path, "is_symlink", lambda _: True)
    with pytest.raises(host.HostResourceUnavailable, match="UNTRUSTED_PATH"):
        host.apply_host_boundary({"available_mib": 9000}, settings=settings)


@pytest.mark.parametrize("available", [True, -1, float("inf")])
def test_invalid_guest_values_rejected(sample, available):
    _, _, settings, _ = sample
    with pytest.raises(host.HostResourceUnavailable, match="GUEST_SAMPLE"):
        host.apply_host_boundary({"available_mib": available}, settings=settings)


def managed_sample(sample, **changes):
    path, clock, settings, write = sample
    write(version=2, publisher_run="b" * 32, generation=1, **changes)
    return path, clock, settings, write


def test_managed_restart_preserves_pin_and_admits_fresh_new_generation(sample):
    _, clock, settings, write = managed_sample(sample, sequence=12)
    first = host.apply_host_boundary({"available_mib": 6000}, settings=settings)
    clock["wall"] += 100
    write(generation=2, publisher_run="c" * 32, publisher_pid=456, sequence=1,
          uptime_ms=1000, observed_unix_ms=clock["wall"])
    # A durable new generation covers process restart / documented host reboot.
    assert host.apply_host_boundary({"available_mib": 6000}, settings=settings) == first


@pytest.mark.parametrize("change", [dict(publisher_pid=456), dict(publisher_run="c" * 32),
                                     dict(sequence=1), dict(uptime_ms=1)],
                         ids=["pid", "run", "sequence", "uptime"])
def test_managed_same_generation_rollback_is_denied(sample, change):
    _, _, settings, write = managed_sample(sample, sequence=12)
    host.apply_host_boundary({"available_mib": 6000}, settings=settings)
    write(**change)
    with pytest.raises(host.HostResourceUnavailable, match="ROLLBACK"):
        host.apply_host_boundary({"available_mib": 6000}, settings=settings)


@pytest.mark.parametrize("change", [dict(generation=1), dict(generation=3, publisher_run="b" * 32),
                                     dict(generation=3, publisher_run="c" * 32, observed_unix_ms=99_999)],
                         ids=["old-generation", "same-run", "old-wall"])
def test_managed_invalid_restart_is_denied(sample, change):
    _, _, settings, write = sample
    write(version=2, generation=2, publisher_run="b" * 32)
    host.apply_host_boundary({"available_mib": 6000}, settings=settings)
    write(**change)
    with pytest.raises(host.HostResourceUnavailable):
        host.apply_host_boundary({"available_mib": 6000}, settings=settings)


def test_managed_restart_cannot_refresh_stale_sample(sample):
    _, clock, settings, write = managed_sample(sample)
    host.apply_host_boundary({"available_mib": 6000}, settings=settings)
    write(generation=2, publisher_run="c" * 32, publisher_pid=456)
    clock["wall"] += 2001
    with pytest.raises(host.HostResourceUnavailable, match="STALE_OR_FUTURE"):
        host.apply_host_boundary({"available_mib": 6000}, settings=settings)


def test_managed_protocol_switch_does_not_silently_rebind_identity(sample):
    _, _, settings, write = sample
    host.apply_host_boundary({"available_mib": 6000}, settings=settings)
    write(version=2, generation=1, publisher_run="b" * 32)
    with pytest.raises(host.HostResourceUnavailable, match="PROTOCOL_CHANGE"):
        host.apply_host_boundary({"available_mib": 6000}, settings=settings)


@pytest.mark.parametrize("change", [dict(generation=0), dict(generation=True),
                                     dict(publisher_run="bad"), dict(publisher_run=["b" * 32])])
def test_managed_invalid_schema_fails_closed(sample, change):
    _, _, settings, write = managed_sample(sample)
    write(**change)
    with pytest.raises(host.HostResourceUnavailable):
        host.apply_host_boundary({"available_mib": 6000}, settings=settings)


def test_managed_low_host_still_denies_without_budget_or_permission_mutation(sample, monkeypatch):
    _, _, settings, _ = managed_sample(sample, available_bytes=4095 * 1048576)
    with execution_scope(max_calls=1) as state:
        before = state.max_calls, state.deadline, state.stop_revision
        monkeypatch.setattr(local_media, "memory_sample", lambda: host.apply_host_boundary(
            {"available_mib": 9000}, settings=settings))
        with pytest.raises(local_media.MediaUnavailable, match="4096"):
            local_media.require_media_memory("synthetic")
        assert not state.attempts and (state.max_calls, state.deadline, state.stop_revision) == before
