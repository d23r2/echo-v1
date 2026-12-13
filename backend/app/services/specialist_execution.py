"""Bounded L0 specialisations of existing skills; no agent or model executor.

Handoffs are local, metadata-only same-plan checkpoints, not disclosure authority.
Registry semantic replay (not specialist agreement) is the verification boundary.
"""

import hashlib
from pathlib import Path

from app import schemas
from app.models import Plan, SkillPattern, ToolRun
from app.services import skill_execution as execution
from app.services import tool_registry as registry


def revision():
    return execution.digest({
        "source": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "schema": schemas.SpecialistContract.model_json_schema(),
    })


def validate_contract(payload):
    contract = payload.specialist
    if contract is None:
        raise ValueError("Specialist contract required")
    keys = [step.key for step in payload.steps]
    if (contract.output_step != keys[-1] or len(keys) != len(set(keys))
            or len(keys) > contract.max_tool_calls):
        raise ValueError("Specialist requires a terminal output and sufficient bounded calls")
    # Every step must contribute to the declared terminal output: no hidden work.
    ancestors = {contract.output_step}
    for step in reversed(payload.steps):
        if step.key not in ancestors:
            raise ValueError("Specialist contains unrelated work")
        ancestors.update(step.depends_on)
        spec = registry.TOOLS.get(step.tool)
        if spec is None or not execution._composable(spec) or step.max_attempts != 1:
            raise ValueError("Specialists require single-attempt verified L0 tools")


def validate_run(contract, payload=None):
    parsed = schemas.SkillExecutableSpec.model_validate(contract["manifest"])
    validate_contract(parsed)
    if (contract.get("specialist_revision") != revision()
            or contract.get("composition_revision") != execution._composition_revision()):
        raise ValueError("Specialist execution contract revision changed")
    if payload is not None and (
        payload.max_tool_calls > parsed.specialist.max_tool_calls
        or payload.deadline_seconds > parsed.specialist.deadline_seconds
    ):
        raise ValueError("Requested resources exceed specialist contract")


def handoff(db, plan_id, *, confirm=False):
    """Reconstruct independently checked evidence; never accept client counters.

Only identifiers/hashes leave this helper: no raw inputs, output bodies, Atlas,
persona, repository source, conversation, objective or error text. GET cannot
confirm an action; a fresh explicit confirmation remains required on resume.
"""
    db.expire_all()
    plan = db.get(Plan, plan_id)
    if plan is None or not plan.execution_json:
        raise ValueError("Specialist plan unavailable")
    state = plan.execution_json
    skill = db.get(SkillPattern, state["skill_id"])
    if (skill is None or skill.archived_at or execution.digest(skill.executable_json) != state["contract_hash"]
            or execution._binding_hash(db, plan) != state.get("binding_hash")):
        raise ValueError("Specialist approved binding changed")
    validate_run(skill.executable_json)
    contract = skill.executable_json["manifest"]["specialist"]
    evidence = []
    valid = True
    # Reuse bounded L0 scope: no model allowances, inherited parent deadline.
    with registry.l0_execution_scope(db):
        for step in plan.steps:
            item = step.execution_json
            if step.status != "completed":
                continue
            spec = registry.TOOLS.get(item["tool"])
            if (spec is None or not execution._composable(spec)
                    or execution.tool_revision(item["tool"]) != item["revision"]
                    or registry.authorization_error(db, item["tool"], confirm)):
                valid = False
                break
            try:
                inputs, provenance = execution._composition_inputs(db, plan, step, confirm)
                fingerprint = execution._fingerprint(db, plan, step, inputs, provenance)
                run = db.get(ToolRun, item.get("result_run"))
                verified = bool(run and run.id in item["runs"] and run.tool_name == item["tool"]
                                and run.input_json == inputs
                                and item.get("output_hash") == run.verified_output_hash
                                and execution._verified(run, spec, fingerprint))
            except (ValueError, KeyError, TypeError):
                verified = False
            if not verified:
                valid = False
                break
            evidence.append({"step": step.title, "run_id": run.id,
                             "tool_revision": item["revision"], "output_hash": run.verified_output_hash})
    # Fail closed as a whole: no partial packet of apparently trusted references.
    if not valid:
        evidence = []
    completed = valid and plan.status == "completed" and len(evidence) == len(plan.steps)
    spent = sum(len(s.execution_json["runs"]) for s in plan.steps)
    core = {
        "contract": "specialist-handoff/1", "role": contract["role"], "level": "L0",
        "plan_id": plan.id, "contract_hash": state["contract_hash"],
        "binding_hash": state["binding_hash"], "deadline": state["deadline"],
        "max_tool_calls": state["max_tool_calls"], "reserved_tool_calls": spent,
        "remaining_tool_calls": max(0, state["max_tool_calls"] - spent),
        "physical_model_calls": 0, "status": plan.status,
        "outcome": "verified" if completed else ("unverified" if not valid else "incomplete"),
        "verification": "registered_semantic_replay", "evidence": evidence,
        "next_action": "consume_verified_receipts" if completed else "inspect_or_resume_same_plan",
        "limitations": ["No model execution or empirical confidence claim",
                        "Local metadata only; no external disclosure authority",
                        "Resume same plan with fresh authority; no handoff redispatch"],
    }
    return {**core, "receipt_sha256": execution.digest(core)}
