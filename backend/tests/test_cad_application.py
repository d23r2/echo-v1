"""Synthetic adapter envelopes; ordinary tests NEVER launch installed CAD."""

import copy
import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

from app import schemas
from app.models import EvaluationResult, SkillPattern, ToolDefinition, ToolRun
from app.providers.base import execution_scope
from app.services import cad_application as cad
from app.services import evaluation_lab, permission_center, plan_engine, skill_execution
from app.services import tool_registry as registry


def request(width="12.5", height="4"):
    return {"cad_json": json.dumps({"width_mm": width, "height_mm": height})}


@pytest.fixture
def fake_native(monkeypatch, tmp_path, db_session):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path))
    monkeypatch.setattr(cad, "_identity", lambda: cad.EXE_SHA256)
    monkeypatch.setattr(cad, "_template_bytes", lambda: b"synthetic blank template")
    registry.ensure_registered(db_session)
    definition = db_session.query(ToolDefinition).filter_by(tool_name=cad.TOOL).one()
    definition.enabled = True  # Synthetic test DB only; production seed stays off.
    db_session.commit()
    calls = []

    def native(folder, guard, *, input_name="input.dxf"):
        guard()
        calls.append(folder)
        if input_name == "template.dwt":
            lines = (folder / "operation.scr").read_text().splitlines()
            index = lines.index("_.PLINE")
            width = lines[index + 2].split(",")[0]
            height = lines[index + 3].split(",")[1]
            preview = cad._preview(request(width, height), registry._CAD_REVISION, registry._DECIMAL_REVISION)
            (folder / "input.dxf").write_bytes(preview["dxf"].encode("ascii"))
        else:
            (folder / "roundtrip.dxf").write_bytes((folder / "input.dxf").read_bytes())
        guard()
    monkeypatch.setattr(cad, "_run_native", native)
    return calls


def prepare(db):
    skill = SkillPattern(name="Synthetic native roundtrip")
    db.add(skill)
    db.commit()
    skill_execution.configure(db, skill.id, schemas.SkillExecutableSpec(version=1, steps=[
        schemas.SkillStepSpec(key="cad", tool=cad.TOOL, inputs={"cad_json": {"$param": "cad_json"}})]))
    plan = skill_execution.create_run(db, skill.id, schemas.SkillRunRequest(
        idempotency_key="synthetic-native-cad", parameters=request(), max_tool_calls=1, deadline_seconds=300))
    plan_engine.approve_plan(db, plan.id)
    return plan


def test_revision_bound_and_confirmation_before_effects(db_session, fake_native):
    assert cad.source_fingerprint(registry._CAD_REVISION, registry._DECIMAL_REVISION) == registry._CAD_APPLICATION_REVISION
    assert registry.run_tool(db_session, cad.TOOL, request()).status == "blocked"
    assert not fake_native
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert run.status == "completed"
    assert len(fake_native) == 2 and run.output_json["run_id"] == run.id
    assert run.output_json["native_invocations"] == 2
    assert registry.output_verified(registry.TOOLS[cad.TOOL], request(), run.output_json,
                                    db=db_session, trusted_run_id=run.id)
    assert registry.current_tool_run() is None


@pytest.mark.parametrize("permission", ["code_execution", "file_write"])
def test_permission_denial_has_no_native_effect(db_session, fake_native, permission):
    permission_center.set_permission_level(db_session, permission, "disabled")
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert run.status in {"failed", "blocked"} and not fake_native


@pytest.mark.parametrize("bad", [{}, {"cad_json": "{}", "path": "private.dwg"},
    {"cad_json": '{"width_mm":"1","height_mm":"2","script":"quit"}'},
    request("10001"), request("0"), request("1\n_QUIT"), {"cad_json": "x" * 1025}])
def test_bounded_input_before_any_files(db_session, fake_native, bad, tmp_path):
    run = registry.run_tool(db_session, cad.TOOL, bad, confirm=True)
    assert run.status == "failed" and not fake_native
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("mutation", ["hash", "geometry", "source", "run", "extra"])
def test_rehashed_forgery_and_native_file_drift_rejected(db_session, fake_native, mutation):
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    out = copy.deepcopy(run.output_json)
    if mutation == "geometry":
        p = fake_native[-1] / "roundtrip.dxf"
        p.write_bytes(p.read_bytes().replace(b"12.500000", b"13.500000"))
        import hashlib
        out["output_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    else:
        out[{"hash": "output_sha256", "source": "revision", "run": "run_id", "extra": "extra"}[mutation]] = "0" * 64
    out["receipt_sha256"] = cad.digest({k: v for k, v in out.items() if k != "receipt_sha256"})
    assert not registry.output_verified(registry.TOOLS[cad.TOOL], request(), out,
                                        db=db_session, trusted_run_id=run.id)


def test_cross_run_substitution_even_same_input_is_rejected(db_session, fake_native):
    first = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    second = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert first.status == second.status == "completed"
    assert not registry.output_verified(registry.TOOLS[cad.TOOL], request(), second.output_json,
                                        db=db_session, trusted_run_id=first.id)
    first.execution_fingerprint = "synthetic"
    first.output_json = second.output_json
    first.verified_output_hash = skill_execution.digest(first.output_json)
    db_session.commit()
    assert not skill_execution._verified(first, registry.TOOLS[cad.TOOL], "synthetic")


def test_native_adapter_stays_disabled_pending_acceptance(db_session):
    registry.ensure_registered(db_session)
    assert not db_session.query(ToolDefinition).filter_by(tool_name=cad.TOOL).one().enabled
    assert registry.run_tool(db_session, cad.TOOL, request(), confirm=True).status == "blocked"


@pytest.mark.parametrize("mode", ["recover", "ambiguous", "cancelled", "revoked", "file_revoked", "expired"])
def test_task13_recovery_and_budget_are_not_redispatched(db_session, fake_native, mode):
    plan = prepare(db_session)
    with execution_scope(max_calls=3, db=db_session) as parent:
        assert skill_execution.resume(db_session, plan.id, confirm=True)["status"] == "completed"
        assert parent.max_calls == 3 and not parent.attempts
    run = db_session.query(ToolRun).one()
    plan.steps[0].status, plan.status = "in_progress", "active"
    if mode == "ambiguous":
        run.status, run.output_json, run.verified_output_hash = "running", None, None
    elif mode == "cancelled":
        plan.status = "cancelled"
    elif mode == "revoked":
        permission_center.set_permission_level(db_session, "code_execution", "disabled")
    elif mode == "file_revoked":
        permission_center.set_permission_level(db_session, "file_write", "disabled")
    elif mode == "expired":
        state = dict(plan.execution_json)
        state["deadline"] = 0
        plan.execution_json = state
    db_session.commit()
    if mode == "cancelled":
        with pytest.raises(ValueError):
            skill_execution.resume(db_session, plan.id, confirm=True)
    else:
        result = skill_execution.resume(db_session, plan.id, confirm=True)
        assert (result["status"] == "completed") is (mode == "recover")
        if mode == "ambiguous":
            assert result["stop_reason"] == "ambiguous_side_effect_requires_resolution"
    assert len(fake_native) == 2 and db_session.query(ToolRun).count() == 1


def test_mid_execution_cancellation_or_revocation_stops(db_session, fake_native, monkeypatch):
    def native(folder, guard, **kwargs):
        permission_center.set_permission_level(db_session, "file_write", "disabled")
        guard()
        pytest.fail("revoked operation must stop")
    monkeypatch.setattr(cad, "_run_native", native)
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert run.status == "failed" and run.output_json is None


def test_plan_cancelled_while_native_running_is_observed(db_session, fake_native, monkeypatch):
    plan = prepare(db_session)
    def native(folder, guard, **kwargs):
        plan.status = "cancelled"
        db_session.commit()
        guard()
        pytest.fail("cancelled plan must stop")
    monkeypatch.setattr(cad, "_run_native", native)
    with pytest.raises(ValueError):
        skill_execution.resume(db_session, plan.id, confirm=True)
    assert db_session.query(ToolRun).one().status == "failed"


def test_expired_deadline_before_file_creation(db_session, fake_native, tmp_path):
    with execution_scope(max_calls=3, latency_ms=0, db=db_session):
        assert registry.run_tool(db_session, cad.TOOL, request(), confirm=True).status == "failed"
    assert not fake_native and not list(tmp_path.iterdir())


def test_job_kills_only_its_synthetic_process_tree(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows JobObject primitive; native adapter unsupported elsewhere")
    import _winapi
    monkeypatch.setattr(cad, "EXE", Path(sys.executable))
    script = ("import subprocess,sys,time;from pathlib import Path;"
              "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']);"
              "Path('child.pid').write_text(str(p.pid));time.sleep(30)")
    process = cad._OwnedProcess([sys.executable, "-c", script], tmp_path, dict(os.environ))
    handle = None
    try:
        import msvcrt
        assert not os.get_handle_inheritable(msvcrt.get_osfhandle(process.logfile.fileno()))
        assert not os.get_handle_inheritable(msvcrt.get_osfhandle(process.nullfile.fileno()))
        end = time.monotonic() + 5
        while not (tmp_path / "child.pid").exists() and time.monotonic() < end:
            time.sleep(0.02)
        assert (tmp_path / "child.pid").exists()
        pid = int((tmp_path / "child.pid").read_text())
        handle = _winapi.OpenProcess(0x100000 | 0x1000, False, pid)
        assert _winapi.WaitForSingleObject(handle, 0) == 258
        process.close()
        assert _winapi.WaitForSingleObject(handle, 5000) == 0
    finally:
        process.close()
        if handle:
            _winapi.CloseHandle(handle)


def test_startup_log_handle_error_cleans_suspended_process(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows owned-process setup primitive")
    import _winapi
    original_create = _winapi.CreateProcess
    original_inherit = os.set_handle_inheritable
    copies = []
    def create(*args):
        result = original_create(*args)
        copies.append(_winapi.OpenProcess(0x100000 | 0x1000, False, result[2]))
        return result
    def inheritance(handle, value):
        if not value:
            raise OSError("synthetic post-create handle-reset failure")
        return original_inherit(handle, value)
    monkeypatch.setattr(cad, "EXE", Path(sys.executable))
    monkeypatch.setattr(_winapi, "CreateProcess", create)
    monkeypatch.setattr(os, "set_handle_inheritable", inheritance)
    try:
        with pytest.raises(OSError):
            cad._OwnedProcess([sys.executable, "-c", "pass"], tmp_path, dict(os.environ))
        assert len(copies) == 1 and _winapi.WaitForSingleObject(copies[0], 1000) == 0
    finally:
        for handle in copies:
            _winapi.CloseHandle(handle)


def test_file_hardlink_and_oversize_rejected(tmp_path):
    path = tmp_path / "synthetic.dxf"
    path.write_bytes(b"x" * (cad.MAX_BYTES + 1))
    with pytest.raises(ValueError):
        cad._read(path)
    path.write_bytes(b"x")
    os.link(path, tmp_path / "alias.dxf")
    with pytest.raises(ValueError):
        cad._read(path)


def synthetic_dxf():
    return cad._preview(request(), registry._CAD_REVISION, registry._DECIMAL_REVISION)["dxf"].encode("ascii")


@pytest.mark.parametrize("mutation", ["missing_eof", "trailing", "double_eof", "double_entities", "outside_entity", "nested_section"])
def test_complete_dxf_document_structure(mutation):
    raw = synthetic_dxf()
    if mutation == "missing_eof":
        raw = raw.removesuffix(b"0\nEOF\n")
    elif mutation == "trailing":
        raw += b"1\ntrailing\n"
    elif mutation == "double_eof":
        raw += b"0\nEOF\n"
    elif mutation == "double_entities":
        raw = raw.replace(b"0\nEOF\n", b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n")
    elif mutation == "outside_entity":
        raw = raw.replace(b"0\nEOF\n", b"0\nLINE\n0\nEOF\n")
    else:
        raw = raw.replace(b"0\nLWPOLYLINE\n", b"0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n")
    with pytest.raises(ValueError):
        cad.geometry(raw)


def test_vertex_association_cannot_be_repaired_by_zipping_separate_axes():
    raw = synthetic_dxf()
    start = raw.index(b"10\n0.000000\n")
    end = raw.index(b"0\nENDSEC\n", start)
    grouped = b"10\n0\n10\n12.5\n10\n12.5\n10\n0\n20\n0\n20\n0\n20\n4\n20\n4\n"
    with pytest.raises(ValueError):
        cad.geometry(raw[:start] + grouped + raw[end:])


@pytest.mark.parametrize("value", ["1e999999999", "1" * 100, "NaN", "1/2", "0.00000000000000000"])
def test_numeric_lexemes_bounded_before_rational_conversion(monkeypatch, value):
    original = cad.Fraction
    def checked(text, *args):
        assert text != value, "unbounded token reached rational conversion"
        return original(text, *args)
    raw = synthetic_dxf().replace(b"12.500000", value.encode("ascii"))
    monkeypatch.setattr(cad, "Fraction", checked)
    with pytest.raises(ValueError):
        cad.geometry(raw)


def test_geometry_respects_inherited_deadline():
    raw = synthetic_dxf()
    with execution_scope(latency_ms=0), pytest.raises(RuntimeError):
        cad.geometry(raw)


def test_native_poll_cancellation_always_closes_owned_job(tmp_path, monkeypatch):
    closed = []
    class Process:
        def __init__(self, args, folder, env):
            assert args[0] == str(cad.EXE) and args[1:5] == ["/i", "input.dxf", "/s", str(folder / "operation.scr")]
            assert "SECRET_SYNTHETIC" not in env
        def poll(self):
            return None
        def close(self):
            closed.append(True)
    monkeypatch.setattr(cad, "_OwnedProcess", Process)
    monkeypatch.setattr(cad, "_memory_ready", lambda: True)
    monkeypatch.setattr(cad, "_identity", lambda: cad.EXE_SHA256)
    monkeypatch.setenv("SECRET_SYNTHETIC", "not-forwarded")
    checks = []
    def guard():
        checks.append(True)
        if len(checks) == 2:
            raise RuntimeError("synthetic cancellation")
    with pytest.raises(RuntimeError):
        cad._run_native(tmp_path, guard)
    assert closed


def test_memory_rejection_never_spawns(tmp_path, monkeypatch):
    monkeypatch.setattr(cad, "_memory_ready", lambda: False)
    monkeypatch.setattr(cad, "_OwnedProcess", lambda *a: pytest.fail("must not spawn"))
    with pytest.raises(cad.CadApplicationFailure):
        cad._run_native(tmp_path, lambda: None)


@pytest.mark.parametrize("invalid", ['bad"name.dxf', 'bad\nname.dxf', 'bad\rname.dxf'])
def test_script_path_cannot_inject_commands(invalid):
    with pytest.raises(cad.CadApplicationFailure):
        cad._export_script(Path(invalid))


def test_only_two_named_native_inputs_are_accepted(tmp_path):
    with pytest.raises(cad.CadApplicationFailure):
        cad._run_native(tmp_path, lambda: None, input_name="private.dwg")


def test_template_drift_fails_closed(monkeypatch):
    monkeypatch.setattr(cad, "_read", lambda path: b"changed synthetic template")
    with pytest.raises(cad.CadApplicationFailure):
        cad._template_bytes()


def test_shared_deadline_stops_second_native_stage(db_session, fake_native, monkeypatch):
    from types import SimpleNamespace
    clock = [100.0]
    original = cad._run_native
    def slow_bootstrap(folder, guard, **kwargs):
        original(folder, guard, **kwargs)
        clock[0] = 191.0
    monkeypatch.setattr(cad, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(cad, "_run_native", slow_bootstrap)
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert run.status == "failed" and run.output_json is None and len(fake_native) == 1


def test_native_input_and_invocation_receipt_fields_are_verified(db_session, fake_native):
    run = registry.run_tool(db_session, cad.TOOL, request(), confirm=True)
    assert run.status == "completed"
    for key in ("native_input_sha256", "native_invocations", "template_sha256"):
        output = dict(run.output_json)
        output[key] = 3 if key == "native_invocations" else "0" * 64
        output["receipt_sha256"] = cad.digest({k: v for k, v in output.items() if k != "receipt_sha256"})
        assert not registry.output_verified(registry.TOOLS[cad.TOOL], run.input_json, output,
                                            db=db_session, trusted_run_id=run.id)


@pytest.mark.parametrize("name", ["../private", "A" * 36, "00000000-0000-0000-0000-000000000000/extra"])
def test_root_contains_only_run_uuid(name):
    with pytest.raises(ValueError):
        cad._folder(name)


def test_lab_contract_checks_do_not_claim_native_acceptance(db_session, monkeypatch):
    monkeypatch.setattr(cad, "_run_native", lambda *a: pytest.fail("lab must not launch CAD"))
    for tamper in (False, True):
        status, reason = evaluation_lab._check_cad_application(db_session, {"tamper": tamper})
        assert status == "pass" and "native" in reason.lower()


def test_lab_records_opt_in_application_contract(db_session, monkeypatch):
    monkeypatch.setattr(evaluation_lab, "load_cases", lambda: [])
    monkeypatch.setattr(cad, "_run_native", lambda *a: pytest.fail("must not launch"))
    run = evaluation_lab.run_evaluation(db_session, include_cad_application=True)
    assert run.total_cases == 2 and run.passed_cases == 2
    rows = db_session.query(EvaluationResult).filter_by(run_id=run.id).all()
    assert len(rows) == 2 and all(r.status == "pass" and "native" in r.reason.lower() for r in rows)


def test_untrusted_service_entry_without_toolrun_is_denied(db_session):
    with pytest.raises(cad.CadApplicationFailure):
        cad.execute(db_session, request(), revision=registry._CAD_APPLICATION_REVISION,
                    cad_revision=registry._CAD_REVISION, decimal_revision=registry._DECIMAL_REVISION)


def test_registry_model_dispatch_remains_denied(db_session, fake_native, monkeypatch):
    from app.providers.base import model_dispatch
    def forbidden(db, inputs):
        with model_dispatch("ollama", "synthetic-denied"):
            pytest.fail("physical dispatch must be denied")
    monkeypatch.setitem(registry.TOOLS, cad.TOOL, replace(registry.TOOLS[cad.TOOL], handler=forbidden))
    assert registry.run_tool(db_session, cad.TOOL, request(), confirm=True).status == "failed"
