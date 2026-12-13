"""Durable, explicit L0 execution on existing plans/steps/tool runs.

No background worker, generated code, provider call or automatic write replay.
Claim leases serialize clients; ambiguous side effects fail closed, not exactly-once
claims across arbitrary external handlers. All artifacts stay in existing SQLite.
"""

import hashlib
import inspect
import json
import os
import socket
import time
import uuid
from contextlib import nullcontext
from datetime import timedelta

from sqlalchemy import case, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from app import schemas
from app.models import Plan, PlanDependency, PlanStep, SkillPattern, ToolRun, _now
from app.providers.base import execution_scope
from app.services import tool_registry as registry


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def tool_revision(name: str) -> str:
    spec = registry.TOOLS.get(name)
    if spec is None or not spec.durable:
        raise ValueError("Tool has no reviewed durable execution contract")
    contract = {"name": name, "implementation": inspect.getsource(spec.handler),
                   "schema": spec.input_schema, "permission": spec.permission_key,
                   "risk": spec.risk_level, "confirm": spec.requires_confirmation,
                   "replay": spec.replay_safe, "cache": spec.cacheable,
                   "outputs": spec.output_keys}
    # No new keys for legacy tools: existing approved revision digests stay stable.
    if spec.output_verifier is not None or spec.contract_revision is not None:
        contract["output_verifier"] = inspect.getsource(spec.output_verifier) if spec.output_verifier else None
        contract["contract_revision"] = spec.contract_revision
    if spec.model_free:
        contract["model_free"] = True
    if spec.verifier_uses_db:
        contract["verifier_uses_db"] = True
    if spec.receipt_binds_run:
        contract["receipt_binds_run"] = True
    return digest(contract)


def _composable(spec):
    return bool(spec.durable and spec.model_free and spec.replay_safe and not spec.cacheable
                and spec.output_verifier and spec.contract_revision and not spec.verifier_uses_db)


def _composition_revision():
    # Additive only: legacy contract/revision hashes are unchanged.
    return digest([inspect.getsource(f) for f in
                   (_composable, _composition_inputs, _fingerprint, _verified, _resume_claimed)])


def _fingerprint(db, plan, step, inputs, provenance=None):
    deps = db.query(PlanDependency).filter(PlanDependency.plan_id == plan.id,
                                         PlanDependency.to_step_id == step.id).all()
    value = {"contract": plan.execution_json["contract_hash"],
             "tool": step.execution_json["tool"], "revision": step.execution_json["revision"],
             "inputs": inputs,
             "dependencies": [db.get(PlanStep, d.from_step_id).execution_json.get("output_hash") for d in deps]}
    if provenance is not None:
        value["composition_sources"] = provenance
        value["composition_plan"] = plan.id
        value["composition_step"] = step.id
    return digest(value)


def _composition_inputs(db, plan, step, confirm, depth=0, memo=None):
    if depth >= 12:
        raise ValueError("Composition dependency depth exceeded")
    memo = {} if memo is None else memo
    if step.id in memo:
        return memo[step.id]
    state = step.execution_json
    inputs, provenance = {}, {}
    for field, value in state["inputs"].items():
        if type(value) is dict:
            if set(value) != {"$step", "output"}:
                raise ValueError("Invalid composition reference")
            source = db.query(PlanStep).filter_by(plan_id=plan.id, title=value["$step"]).one_or_none()
            if (source is None or source.order_index >= step.order_index or source.status != "completed"
                    or not db.query(PlanDependency).filter_by(plan_id=plan.id,
                        from_step_id=source.id, to_step_id=step.id).first()):
                raise ValueError("Composition dependency unavailable")
            prior = source.execution_json
            spec = registry.TOOLS.get(prior["tool"])
            if (spec is None or not _composable(spec) or value["output"] not in spec.output_keys
                    or tool_revision(prior["tool"]) != prior["revision"]
                    or registry.authorization_error(db, prior["tool"], confirm)):
                raise ValueError("Composition source authority changed")
            source_inputs, source_provenance = _composition_inputs(db, plan, source, confirm, depth + 1, memo)
            fingerprint = _fingerprint(db, plan, source, source_inputs, source_provenance)
            run = db.get(ToolRun, prior.get("result_run")) if prior.get("result_run") else None
            if (not run or run.id not in prior["runs"] or run.tool_name != prior["tool"]
                    or run.input_json != source_inputs or prior.get("output_hash") != run.verified_output_hash
                    or not _verified(run, spec, fingerprint)):
                raise ValueError("Composition source integrity failed")
            if registry.authorization_error(db, prior["tool"], confirm):
                raise ValueError("Composition source authority changed")
            value_out = run.output_json.get(value["output"])
            provenance[field] = {"step": source.id, "run": run.id, "output": value["output"],
                                 "hash": run.verified_output_hash, "fingerprint": fingerprint}
        else:
            value_out = value
        if type(value_out) is not str or len(value_out.encode("utf-8")) > 4000:
            raise ValueError("Composition requires bounded string inputs")
        inputs[field] = value_out
    memo[step.id] = inputs, provenance
    return inputs, provenance


def configure(db: Session, skill_id: str, payload: schemas.SkillExecutableSpec) -> dict:
    skill = db.get(SkillPattern, skill_id)
    if skill is None or skill.archived_at:
        raise ValueError("Active skill required")
    # Preserve exact legacy manifests/hashes when no specialist contract is set.
    manifest = payload.model_dump(exclude_none=True)
    if payload.specialist is not None:
        from app.services.specialist_execution import validate_contract
        validate_contract(payload)
    if len(json.dumps(manifest)) > 32000:
        raise ValueError("Skill manifest too large")
    keys = [s.key for s in payload.steps]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate step keys")
    # Earlier-only dependencies provide a bounded, acyclic executable order.
    revisions = {}
    composed = payload.specialist is not None or any(
        isinstance(v, dict) and "$step" in v for s in payload.steps for v in s.inputs.values())
    for i, step in enumerate(payload.steps):
        revisions[step.tool] = tool_revision(step.tool)
        spec = registry.TOOLS[step.tool]
        if set(step.inputs) != set(spec.input_schema):
            raise ValueError("Inputs must match the registered tool schema")
        for value in step.inputs.values():
            if isinstance(value, dict):
                if set(value) == {"$param"} and value["$param"]:
                    continue
                if (set(value) != {"$step", "output"} or value["$step"] not in keys[:i]
                        or value["$step"] not in step.depends_on):
                    raise ValueError("Only explicit earlier dependency outputs or parameters are supported")
                source = payload.steps[keys.index(value["$step"])]
                if value["output"] not in registry.TOOLS[source.tool].output_keys:
                    raise ValueError("Output must be a declared root field")
        if composed and not _composable(spec):
            raise ValueError("Composition requires reviewed model-free semantic tools")
        if any(dep not in keys[:i] for dep in step.depends_on):
            raise ValueError("Dependencies must reference earlier steps")
    contract = {"manifest": manifest, "revisions": revisions}
    if composed:
        contract["composition_revision"] = _composition_revision()
    if payload.specialist is not None:
        from app.services.specialist_execution import revision
        contract["specialist_revision"] = revision()
    if skill.executable_json and skill.executable_json != contract:
        if payload.version <= skill.executable_json["manifest"]["version"]:
            raise ValueError("Changed skill requires a higher version")
    skill.executable_json = contract
    db.commit()
    return {"skill_id": skill.id, "version": payload.version, "contract_hash": digest(contract)}


def create_run(db: Session, skill_id: str, payload: schemas.SkillRunRequest) -> Plan:
    from app.services.permission_center import run_execution_state

    if not run_execution_state(db=db)[0]:
        raise ValueError("Owner stop is active")
    db.expire_all()
    skill = db.get(SkillPattern, skill_id)
    if skill is None or skill.archived_at or not skill.executable_json:
        raise ValueError("Configured active executable skill required")
    contract = skill.executable_json
    if contract["manifest"].get("specialist") is not None:
        from app.services.specialist_execution import validate_run
        validate_run(contract, payload)
    steps = schemas.SkillExecutableSpec.model_validate(contract["manifest"]).steps
    needed = {v["$param"] for s in steps for v in s.inputs.values() if isinstance(v, dict) and "$param" in v}
    if set(payload.parameters) != needed or any(len(v) > 4000 for v in payload.parameters.values()):
        raise ValueError("Exact bounded parameters required")
    fingerprint = digest({"skill": skill_id, "contract": contract,
                          "request": payload.model_dump(exclude={"idempotency_key"})})
    plan_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "echo:skill-run:" + payload.idempotency_key))
    existing = db.get(Plan, plan_id)
    if existing:
        if existing.execution_json.get("request_hash") != fingerprint:
            raise ValueError("Idempotency key already binds another request")
        return existing
    plan = Plan(id=plan_id, objective="Execute approved reusable skill",
                execution_json={"skill_id": skill_id, "contract_hash": digest(contract),
                                "request_hash": fingerprint, "max_tool_calls": payload.max_tool_calls,
                                "deadline": time.time() + payload.deadline_seconds})
    db.add(plan)
    ids = {s.key: str(uuid.uuid4()) for s in steps}
    for i, s in enumerate(steps):
        inputs = {k: payload.parameters[v["$param"]] if isinstance(v, dict) and "$param" in v else v
                  for k, v in s.inputs.items()}
        if any(len(v.encode("utf-8")) > 4000 if "composition_revision" in contract else len(v) > 4000
               for v in inputs.values() if isinstance(v, str)):
            db.rollback()
            raise ValueError("Step input too large")
        db.add(PlanStep(id=ids[s.key], plan_id=plan.id, title=s.key, order_index=i,
                        execution_json={"tool": s.tool, "inputs": inputs,
                                        "revision": contract["revisions"][s.tool],
                                        "max_attempts": s.max_attempts, "runs": []}))
        for dependency in s.depends_on:
            db.add(PlanDependency(plan_id=plan.id, from_step_id=ids[dependency], to_step_id=ids[s.key]))
    try:
        db.flush()
        plan.execution_json = {**plan.execution_json, "binding_hash": _binding_hash(db, plan)}
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(Plan, plan_id)
        if existing and existing.execution_json.get("request_hash") == fingerprint:
            return existing
        raise ValueError("Idempotency reservation conflict") from None
    return plan


def _binding_hash(db, plan):
    steps = db.query(PlanStep).filter(PlanStep.plan_id == plan.id).order_by(PlanStep.order_index, PlanStep.id).all()
    dependencies = db.query(PlanDependency).filter(PlanDependency.plan_id == plan.id).all()
    return digest({"skill": plan.execution_json["skill_id"],
        "contract": plan.execution_json["contract_hash"],
        "request": plan.execution_json["request_hash"],
        "max_tool_calls": plan.execution_json["max_tool_calls"], "deadline": plan.execution_json["deadline"],
        "steps": [{"id": s.id, "key": s.title, "order": s.order_index,
                   **{k: s.execution_json[k] for k in ("tool", "inputs", "revision", "max_attempts")}} for s in steps],
        "dependencies": sorted((d.from_step_id, d.to_step_id, d.dependency_type) for d in dependencies)})


def summary(db: Session, plan_id: str) -> dict:
    db.expire_all()
    plan = db.get(Plan, plan_id)
    if plan is None or not plan.execution_json:
        raise ValueError("Executable plan not found")
    return {"plan_id": plan.id, "status": plan.status,
            "stop_reason": plan.execution_json.get("stop_reason"),
            "steps": [{"id": s.id, "key": s.title, "status": s.status,
                       "tool": s.execution_json["tool"],
                       "reserved_attempts": len(s.execution_json.get("runs", [])),
                       "run_id": s.execution_json.get("result_run"),
                       "cache_hit": s.execution_json.get("cache_hit", False)} for s in plan.steps]}


def _verified(run: ToolRun | None, spec, fingerprint: str) -> bool:
    return bool(run and run.status == "completed" and run.execution_fingerprint == fingerprint
                and isinstance(run.output_json, dict) and run.output_json.get("available") is not False
                and all(k in run.output_json for k in spec.output_keys)
                and run.verified_output_hash == digest(run.output_json)
                and registry.output_verified(spec, run.input_json, run.output_json, db=object_session(run)))


def _process_birth(pid: int) -> str | None:
    """Read-only process identity: 'dead', birth identity, or None if unknown.

    Never use os.kill(pid, 0): its Windows semantics can terminate a process.
    Access-denied/unsupported states fail closed; PID reuse is distinguished.
    """
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        kernel.GetProcessTimes.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00101000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not handle:
            return "dead" if ctypes.get_last_error() == 87 else None
        try:
            state = kernel.WaitForSingleObject(handle, 0)
            if state == 0:
                return "dead"
            if state != 258:
                return None
            creation, end, system, user = (wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(v) for v in (creation, end, system, user))):
                return None
            return str((creation.dwHighDateTime << 32) | creation.dwLowDateTime)
        finally:
            kernel.CloseHandle(handle)
    if os.name == "posix":
        from pathlib import Path
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
        except FileNotFoundError:
            return "dead" if Path("/proc/self/stat").exists() else None
        except OSError:
            return None
        try:
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            fields = stat.rsplit(")", 1)[1].split()
            if fields[0] == "Z":
                return "dead"
            return boot + ":" + fields[19]
        except (OSError, IndexError):
            return None
    return None


def _owner_identity() -> str:
    birth = _process_birth(os.getpid())
    if birth in {None, "dead"}:
        raise ValueError("Worker process identity unavailable")
    return json.dumps({"host": digest(socket.gethostname()), "pid": os.getpid(), "birth": birth}, sort_keys=True)


def _dead_owner(encoded: str | None) -> bool:
    try:
        value = json.loads(encoded or "null")
        if (not isinstance(value, dict) or value.get("host") != digest(socket.gethostname())
                or type(value.get("pid")) is not int or not 0 < value["pid"] <= 0xFFFFFFFF
                or not isinstance(value.get("birth"), str)):
            return False
        actual = _process_birth(value["pid"])
        return actual is not None and (actual == "dead" or actual != value["birth"])
    except (ValueError, TypeError, OSError):
        return False


def _claim(db, plan_id, token, model=Plan, lease_seconds=60):
    now = _now()
    db.expire_all()
    prior = db.get(model, plan_id)
    reclaim = []
    if prior is not None and prior.execution_token and _dead_owner(prior.execution_owner):
        # OS liveness alone is insufficient: CAS also fences a replacement owner.
        reclaim.append((model.execution_token == prior.execution_token)
                       & (model.execution_owner == prior.execution_owner))
    owner = _owner_identity()
    n = db.query(model).filter(model.id == plan_id, or_(model.execution_token.is_(None),
        model.execution_lease_until < now, *reclaim)).update(
        {model.execution_token: token, model.execution_owner: owner,
         model.execution_lease_until: now + timedelta(seconds=lease_seconds)},
        synchronize_session=False)
    db.commit()
    if n != 1:
        raise ValueError("Plan execution is already claimed")


def _owner(db, plan_id, token):
    db.expire_all()
    p = db.get(Plan, plan_id)
    if p.execution_token != token or p.superseded_by_plan_id or p.status not in {"approved", "active", "blocked", "completed"}:
        raise ValueError("Execution ownership changed; inspect checkpoints")
    return p


def _reserve_owner(db, plan_id, token, model=Plan):
    now = _now()
    claimed = db.query(model).filter(model.id == plan_id, model.execution_token == token,
                                    model.status != "cancelled",
                                    model.execution_lease_until > now).update(
        {model.execution_lease_until: case(
            (model.execution_lease_until > now + timedelta(seconds=60), model.execution_lease_until),
            else_=now + timedelta(seconds=60))}, synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise ValueError("Execution lease expired; inspect checkpoints")


def _has_specialist_contract(skill):
    if (skill is None or not isinstance(skill.executable_json, dict)
            or not isinstance(skill.executable_json.get("manifest"), dict)):
        raise ValueError("Executable skill contract unavailable; inspect checkpoints")
    return skill.executable_json["manifest"].get("specialist") is not None


def resume(db: Session, plan_id: str, *, confirm: bool = False) -> dict:
    plan = db.get(Plan, plan_id)
    if plan is None or not plan.execution_json or plan.status not in {"approved", "active", "blocked", "completed"}:
        raise ValueError("Explicitly approved executable plan required")
    skill = db.get(SkillPattern, plan.execution_json["skill_id"])
    if _has_specialist_contract(skill):
        from app.services.specialist_execution import validate_run
        validate_run(skill.executable_json)
    token = str(uuid.uuid4())
    _claim(db, plan_id, token)
    try:
        # Reuse isolated L0 enforcement without mutating a reasoning caller's state.
        remaining_ms = max(0, (plan.execution_json["deadline"] - time.time()) * 1000)
        with registry.l0_execution_scope(db, latency_ms=remaining_ms):
            result = _resume_claimed(db, plan_id, token, confirm)
            skill = db.get(SkillPattern, plan.execution_json["skill_id"])
            if _has_specialist_contract(skill):
                from app.services.specialist_execution import handoff
                result["specialist"] = handoff(db, plan_id, confirm=confirm)
            return result
    finally:
        db.rollback()
        db.query(Plan).filter(Plan.id == plan_id, Plan.execution_token == token).update(
            {Plan.execution_token: None, Plan.execution_lease_until: None}, synchronize_session=False)
        db.commit()


def _stop(db, plan, reason, token):
    _reserve_owner(db, plan.id, token)
    plan.status = "blocked"
    plan.execution_json = {**plan.execution_json, "stop_reason": reason}
    db.commit()
    return summary(db, plan.id)


def _resume_claimed(db, plan_id, token, confirm):
    plan = _owner(db, plan_id, token)
    if _binding_hash(db, plan) != plan.execution_json.get("binding_hash"):
        return _stop(db, plan, "approved_binding_changed", token)
    skill = db.get(SkillPattern, plan.execution_json["skill_id"])
    if skill is None or skill.archived_at or digest(skill.executable_json) != plan.execution_json["contract_hash"]:
        return _stop(db, plan, "skill_contract_changed", token)
    composed = "composition_revision" in skill.executable_json
    if composed and skill.executable_json["composition_revision"] != _composition_revision():
        return _stop(db, plan, "composition_revision_changed", token)
    registry.ensure_registered(db)
    _reserve_owner(db, plan_id, token)
    plan.status = "active"
    plan.execution_json = {**plan.execution_json, "stop_reason": None}
    db.commit()
    for step_id in [s.id for s in plan.steps]:
        plan = _owner(db, plan_id, token)
        skill = db.get(SkillPattern, plan.execution_json["skill_id"])
        if skill is None or skill.archived_at or digest(skill.executable_json) != plan.execution_json["contract_hash"]:
            return _stop(db, plan, "skill_contract_changed", token)
        step = db.get(PlanStep, step_id)
        state = step.execution_json
        tool = state["tool"]
        if time.time() >= plan.execution_json["deadline"]:
            return _stop(db, plan, "deadline_exceeded", token)
        if tool_revision(tool) != state["revision"]:
            return _stop(db, plan, "tool_revision_changed", token)
        reason = registry.authorization_error(db, tool, confirm)
        if reason:
            return _stop(db, plan, "permission_or_confirmation_required", token)
        if time.time() >= plan.execution_json["deadline"]:
            return _stop(db, plan, "deadline_exceeded", token)
        spec = registry.TOOLS[tool]
        deps = db.query(PlanDependency).filter(PlanDependency.plan_id == plan_id,
                                             PlanDependency.to_step_id == step.id).all()
        if any(db.get(PlanStep, d.from_step_id).status != "completed" for d in deps):
            return _stop(db, plan, "dependency_incomplete", token)
        inputs, provenance = state["inputs"], None
        if composed:
            try:
                inputs, provenance = _composition_inputs(db, plan, step, confirm)
            except (ValueError, KeyError, TypeError):
                _owner(db, plan_id, token)
                return _stop(db, plan, "composition_integrity_or_authority_failed", token)
            plan = _owner(db, plan_id, token)
            if time.time() >= plan.execution_json["deadline"]:
                return _stop(db, plan, "deadline_exceeded", token)
        fingerprint = _fingerprint(db, plan, step, inputs, provenance)
        result = db.get(ToolRun, state.get("result_run")) if state.get("result_run") else None
        if step.status == "completed":
            verified = _verified(result, spec, fingerprint)
            if composed:
                plan = _owner(db, plan_id, token)
                verified = bool(verified and result.id in state["runs"] and result.tool_name == tool
                                and result.input_json == inputs
                                and state.get("output_hash") == result.verified_output_hash)
            if time.time() >= plan.execution_json["deadline"]:
                return _stop(db, plan, "deadline_exceeded", token)
            if not verified:
                return _stop(db, plan, "checkpoint_integrity_failed", token)
            continue
        runs = [db.get(ToolRun, rid) for rid in state["runs"]]
        if any(r is None for r in runs):
            return _stop(db, plan, "checkpoint_integrity_failed", token)
        if runs:
            last = runs[-1]
            # A crash between tool completion and step commit needs no redispatch.
            verified = _verified(last, spec, fingerprint)
            if composed:
                plan = _owner(db, plan_id, token)
                verified = bool(verified and last.tool_name == tool and last.input_json == inputs)
            if time.time() >= plan.execution_json["deadline"]:
                return _stop(db, plan, "deadline_exceeded", token)
            if verified:
                _complete(db, step, last, False, plan_id, token)
                continue
            if composed and last.status == "completed":
                return _stop(db, plan, "checkpoint_integrity_failed", token)
            if last.status == "pending":
                # Fence an old worker BEFORE permitting a replacement attempt.
                _reserve_owner(db, plan_id, token)
                db.query(ToolRun).filter(ToolRun.id == last.id, ToolRun.status == "pending").update(
                    {ToolRun.status: "cancelled_before_dispatch"}, synchronize_session=False)
                db.commit()
                db.refresh(last)
            if not spec.replay_safe and last.status not in {"cancelled_before_dispatch", "blocked"}:
                return _stop(db, plan, "ambiguous_side_effect_requires_resolution", token)
            if last.status == "running":
                _reserve_owner(db, plan_id, token)
                last.status = "interrupted_unknown"
                db.commit()
        if spec.cacheable:
            candidates = db.query(ToolRun).filter(ToolRun.execution_fingerprint == fingerprint,
                ToolRun.status == "completed", ToolRun.completed_at >= _now() - timedelta(seconds=300)).order_by(
                    ToolRun.completed_at.desc()).limit(20).all()
            cached = next((r for r in candidates if _verified(r, spec, fingerprint)), None)
            if cached:
                _complete(db, step, cached, True, plan_id, token)
                continue
        spent = sum(len(s.execution_json["runs"]) for s in plan.steps)
        if len(runs) >= state["max_attempts"] or spent >= plan.execution_json["max_tool_calls"]:
            return _stop(db, plan, "tool_attempt_budget_exhausted", token)
        if composed:
            plan = _owner(db, plan_id, token)
        _reserve_owner(db, plan_id, token)  # transaction fence with the reservation below
        run = ToolRun(tool_name=tool, status="pending", input_json=inputs, execution_fingerprint=fingerprint)
        db.add(run)
        db.flush()
        step.execution_json = {**state, "runs": [*state["runs"], run.id]}
        step.status = "in_progress"
        db.commit()  # durable reservation before calling the shared tool boundary
        # Reuse the registry's isolated L0 scope: do not clamp a reasoning caller's budget.
        scope = registry._tool_execution_scope(spec, db) if composed else nullcontext()
        with scope, execution_scope(max_calls=0, latency_ms=max(0, (plan.execution_json["deadline"] - time.time()) * 1000), db=db):
            run = registry.run_tool(db, tool, inputs, confirm, prepared_run_id=run.id,
                                    deadline=plan.execution_json["deadline"])
        plan = _owner(db, plan_id, token)
        if not _verified(run, spec, fingerprint):
            return _stop(db, plan, "tool_failed_or_unverified", token)
        if time.time() >= plan.execution_json["deadline"]:
            return _stop(db, plan, "completed_late_requires_resolution", token)
        run.verified_output_hash = digest(run.output_json)
        _complete(db, step, run, False, plan_id, token)
    plan = _owner(db, plan_id, token)
    _reserve_owner(db, plan_id, token)
    plan.status = "completed"
    db.commit()
    return summary(db, plan_id)


def _complete(db, step, run, cache_hit, plan_id, token):
    _reserve_owner(db, plan_id, token)
    step.status = "completed"
    step.execution_json = {**step.execution_json, "result_run": run.id,
                           "output_hash": run.verified_output_hash, "cache_hit": cache_hit}
    db.commit()
