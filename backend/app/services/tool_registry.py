"""ECHO Action + Reliability Core v1 — Internal Plugin / Tool System.

Not a public marketplace, not third-party tool loading — an internal
registry over functions that already exist, same relationship
action_system.py has to its own handlers. Most tools here literally
delegate to action_system.py's handlers (search/create/summarize logic
lives in exactly one place) rather than duplicating them; this module adds
the tool-shaped wrapper (input/output schema metadata, its own risk/
confirmation flow) plus the two placeholder tools that don't belong in the
Action System (camera/voice foundations).
"""

import logging
import time
from collections.abc import Callable
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import Project, Task, ToolDefinition, ToolRun, _now
from app.providers.base import (
    DispatchBlocked,
    ExecutionState,
    check_execution_deadline,
    current_execution,
    execution_scope,
)
from app.services import action_system, permission_center

logger = logging.getLogger(__name__)

Handler = Callable[[Session, dict], dict]


@dataclass(frozen=True)
class ToolSpec:
    tool_name: str
    display_name: str
    description: str
    category: str
    handler: Handler
    risk_level: str = "low"
    requires_confirmation: bool = False
    permission_key: str | None = None
    input_schema: dict = field(default_factory=dict)
    durable: bool = False
    replay_safe: bool = False
    cacheable: bool = False
    output_keys: tuple[str, ...] = ()
    output_verifier: Callable[..., bool] | None = None
    contract_revision: str | None = None
    model_free: bool = False
    verifier_uses_db: bool = False
    receipt_binds_run: bool = False
    enabled_by_default: bool = True


# Fixed reviewed pin of calculator + replay source, not an automatically trusted digest.
_MATH_REVISION = "6ee484b6a422d3990e29dca062fc81a4a7d13d00baec00379dfc6538a91931f3"
_ARTIFACT_REVISION = "9d77016d0eb25c56269c235e22d61cb63b9f3f7dd8b279bd0876cea937f6660c"
_DECIMAL_REVISION = "7527ddfc09ab43dbfb645148667ef608db127e9bd07e15a6cecf819bf23cf29c"
_REPORT_REVISION = "8714276503fdcaf3b8d53ecfa53816c8753590e3d20aa2ef4addb43305bad21b"
_INSPECTION_REVISION = "d1ad2bc13b68162e2dba121659a23fa3b6455c173504fd1f4ca1f36635d8165b"
_ENGINEERING_REVISION = "13da1bb295a85c2784432b5299a97d728098a4c1964e52f8007cc3cbb9ca4b58"
_SCENARIO_REVISION = "3f4a5b262e34e9b6f26d605bd09ef2db43b1673baba5f7b221288c0340aa19f1"
_CAD_REVISION = "8c9b12a21faef4955094959e9c3b71208a9d7c0f5d4a4e43012863d07cd3d20f"
_CAD_APPLICATION_REVISION = "ca5a9f56cbd15db0d1281443f613d780d56deb8470a259b608e275e296f0dbfc"
_active_tool_run: ContextVar[str | None] = ContextVar("active_tool_run", default=None)


def current_tool_run():
    return _active_tool_run.get()


@contextmanager
def _run_scope(run_id):
    token = _active_tool_run.set(run_id)
    try:
        yield
    finally:
        _active_tool_run.reset(token)


def _handle_cad_application(db: Session, input: dict) -> dict:
    from app.services.cad_application import execute
    return execute(db, input, revision=_CAD_APPLICATION_REVISION,
                   cad_revision=_CAD_REVISION, decimal_revision=_DECIMAL_REVISION)


def _verify_cad_application(db: Session, input: dict, output: dict) -> bool:
    from app.services.cad_application import verify
    return verify(db, input, output, revision=_CAD_APPLICATION_REVISION,
                  cad_revision=_CAD_REVISION, decimal_revision=_DECIMAL_REVISION)


def _artifact_dependencies():
    return {"math": _MATH_REVISION, "decimal": _DECIMAL_REVISION, "report": _REPORT_REVISION}


def _handle_artifact_preview(db: Session, input: dict) -> dict:
    from app.services.structured_artifacts import preview
    return preview(input, expected_revision=_ARTIFACT_REVISION, revisions=_artifact_dependencies())


def _verify_artifact_preview(input: dict, output: dict) -> bool:
    from app.services.structured_artifacts import verify
    return verify(input, output, expected_revision=_ARTIFACT_REVISION, revisions=_artifact_dependencies())


def _handle_artifact_export(db: Session, input: dict) -> dict:
    from app.services.structured_artifacts import export
    return export(db, input, expected_revision=_ARTIFACT_REVISION, revisions=_artifact_dependencies())


def _verify_artifact_export(db: Session, input: dict, output: dict) -> bool:
    from app.services.structured_artifacts import verify_export
    return verify_export(db, input, output, expected_revision=_ARTIFACT_REVISION, revisions=_artifact_dependencies())


def _handle_mathematics(db: Session, input: dict) -> dict:
    from app.services.mathematical_execution import calculate
    return calculate(input, expected_revision=_MATH_REVISION, calculation_revision=_DECIMAL_REVISION)


def _verify_mathematics(input: dict, output: dict) -> bool:
    from app.services.mathematical_execution import verify
    return verify(input, output, expected_revision=_MATH_REVISION, calculation_revision=_DECIMAL_REVISION)


def _handle_cad_preview(db: Session, input: dict) -> dict:
    from app.services.cad_preview import preview
    return preview(input, expected_revision=_CAD_REVISION, calculation_revision=_DECIMAL_REVISION)


def _verify_cad_preview(input: dict, output: dict) -> bool:
    from app.services.cad_preview import verify
    return verify(input, output, expected_revision=_CAD_REVISION, calculation_revision=_DECIMAL_REVISION)


def _handle_scenario_report(db: Session, input: dict) -> dict:
    from app.services.scenario_report import render
    return render(input, expected_revision=_SCENARIO_REVISION, calculation_revision=_DECIMAL_REVISION,
                  engineering_revision=_ENGINEERING_REVISION, report_revision=_REPORT_REVISION)


def _verify_scenario_report(input: dict, output: dict) -> bool:
    from app.services.scenario_report import verify
    return verify(input, output, expected_revision=_SCENARIO_REVISION, calculation_revision=_DECIMAL_REVISION,
                  engineering_revision=_ENGINEERING_REVISION, report_revision=_REPORT_REVISION)


def _handle_engineering(db: Session, input: dict) -> dict:
    from app.services.engineering_calculation import calculate
    return calculate(input, expected_revision=_ENGINEERING_REVISION, calculation_revision=_DECIMAL_REVISION)


def _verify_engineering(input: dict, output: dict) -> bool:
    from app.services.engineering_calculation import verify
    return verify(input, output, expected_revision=_ENGINEERING_REVISION, calculation_revision=_DECIMAL_REVISION)


def _handle_repository_inspection(db: Session, input: dict) -> dict:
    from app.services.repository_inspection import inspect
    return inspect(db, input, expected_revision=_INSPECTION_REVISION)


def _verify_repository_inspection(db: Session, input: dict, output: dict) -> bool:
    from app.services.repository_inspection import verify
    return verify(db, input, output, expected_revision=_INSPECTION_REVISION)


def _handle_report_preview(db: Session, input: dict) -> dict:
    from app.services.report_preview import preview
    return preview(input, expected_revision=_REPORT_REVISION, calculation_revision=_DECIMAL_REVISION)


def _verify_report_preview(input: dict, output: dict) -> bool:
    from app.services.report_preview import verify
    return verify(input, output, expected_revision=_REPORT_REVISION, calculation_revision=_DECIMAL_REVISION)


def _handle_decimal(db: Session, input: dict) -> dict:
    from app.services.calculation_receipts import calculate
    return calculate(input, expected_revision=_DECIMAL_REVISION)


def _verify_decimal(input: dict, output: dict) -> bool:
    from app.services.calculation_receipts import verify
    return verify(input, output, expected_revision=_DECIMAL_REVISION)


def l0_execution_scope(db: Session | None = None, *, latency_ms: float | None = None):
    # Zero calls cannot enlarge an outer budget. Use a separate zero-call state
    # so L0 execution does not permanently clamp its caller's remaining budget.
    state = ExecutionState(max_calls=0)
    if latency_ms is not None:
        state.deadline = time.monotonic() + max(0, latency_ms) / 1000
    parent = current_execution()
    if parent is not None:
        state.deadline = min(state.deadline, parent.deadline)
        state.stop_revision = parent.stop_revision
    return execution_scope(state=state, max_calls=0, db=db)


def _tool_execution_scope(spec: ToolSpec, db: Session | None = None):
    return l0_execution_scope(db) if spec.model_free else nullcontext()


def output_verified(spec: ToolSpec, input: dict, output: dict, *, db: Session | None = None,
                    trusted_run_id: str | None = None) -> bool:
    """Optional semantic boundary; existing tools retain their original contract."""
    if spec.output_verifier is None:
        return not spec.verifier_uses_db
    if spec.receipt_binds_run:
        if trusted_run_id is None and db is not None:
            # Task13 already supplies the actual persisted JSON attribute objects.
            # Bind to their unique owning ORM row, not to a caller's receipt ID.
            # Copies/unattached receipts require an explicit trusted identity.
            owners = [row.id for row in db.identity_map.values() if isinstance(row, ToolRun)
                      and row.input_json is input and row.output_json is output]
            if len(owners) == 1:
                trusted_run_id = owners[0]
        if not trusted_run_id or type(output) is not dict or output.get("run_id") != trusted_run_id:
            return False
    try:
        with _tool_execution_scope(spec, db):
            if spec.verifier_uses_db:
                return db is not None and spec.output_verifier(db, input, output) is True
            return spec.output_verifier(input, output) is True
    except Exception:  # noqa: BLE001 -- failed verifier never certifies output
        return False


def _camera_capture_placeholder(db: Session, input: dict) -> dict:
    return {"available": False, "reason": "Camera/visual analysis is not configured yet — this is a v1 foundation placeholder."}


def _voice_input_placeholder(db: Session, input: dict) -> dict:
    return {"available": False, "reason": "Voice input runs entirely in the browser (Web Speech API) — there is nothing for the backend to do here. This tool exists as a registry placeholder for a future server-side STT adapter."}


def _handle_project_search(db: Session, input: dict) -> dict:
    """ECHO Layer 2D — fills a real gap the Tool Strategy Engine needs
    (context_router.py's "projects" ContextSource had no matching tool
    before this): a plain, read-only project lookup, same query-shape as
    the other read tools above."""
    query = (input.get("query") or "").strip()
    q = db.query(Project).filter(Project.status != "archived")
    if query:
        q = q.filter(Project.title.ilike(f"%{query}%"))
    projects = q.order_by(Project.last_touched_at.desc()).limit(10).all()
    return {"projects": [{"id": p.id, "title": p.title, "status": p.status, "priority": p.priority} for p in projects]}


def _handle_task_search(db: Session, input: dict) -> dict:
    """ECHO Layer 2D — same rationale as _handle_project_search() above,
    for the "tasks" ContextSource."""
    query = (input.get("query") or "").strip()
    q = db.query(Task).filter(Task.status != "done")
    if query:
        q = q.filter(Task.title.ilike(f"%{query}%"))
    tasks = q.order_by(Task.sort_order.asc()).limit(10).all()
    return {"tasks": [{"id": t.id, "title": t.title, "status": t.status, "due_at": t.due_at.isoformat() if t.due_at else None} for t in tasks]}


TOOLS: dict[str, ToolSpec] = {
    t.tool_name: t
    for t in [
        ToolSpec("autocad_dxf_roundtrip", "AutoCAD synthetic DXF roundtrip", "Named local AutoCAD2024 adapter; synthetic rectangles only, no existing documents or arbitrary commands. Requires confirmed code execution and file writes.",
                 "engineering", _handle_cad_application, permission_key="code_execution", requires_confirmation=True,
                 risk_level="high", input_schema={"cad_json": "str"}, durable=True, replay_safe=False,
                 cacheable=False, model_free=True, verifier_uses_db=True,
                 receipt_binds_run=True,
                 enabled_by_default=False,
                 output_keys=("contract", "run_id", "output_sha256", "receipt_sha256"),
                 output_verifier=_verify_cad_application, contract_revision=_CAD_APPLICATION_REVISION),
        ToolSpec("artifact_preview", "Editable structured report preview", "Bounded local report/math source; citations pending export validation; no writes.",
                 "report", _handle_artifact_preview, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"artifact_json": "str"}, durable=True, replay_safe=True, cacheable=False,
                 output_keys=("artifact_json", "receipt_sha256"), output_verifier=_verify_artifact_preview,
                 contract_revision=_ARTIFACT_REVISION, model_free=True),
        ToolSpec("artifact_export", "Export structured report to Library", "Explicit local JSON/Markdown/CSV export including selected Atlas original-source quote validation; claims unverified.",
                 "report", _handle_artifact_export, permission_key="file_write", requires_confirmation=True,
                 risk_level="high", input_schema={"artifact_json": "str", "format": "str"},
                 durable=True, replay_safe=False, cacheable=False, model_free=True,
                 output_keys=("library_id", "export_sha256", "bytes_sha256", "format"),
                 output_verifier=_verify_artifact_export, verifier_uses_db=True, contract_revision=_ARTIFACT_REVISION),
        ToolSpec("mathematical_execute", "Bounded mathematical operators", "Reusable fixed-point vectors, matrix-vector products and polynomials; no expressions, export or design certification.",
                 "mathematics", _handle_mathematics, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"operation": "str", "left_json": "str", "right_json": "str"},
                 durable=True, replay_safe=True, cacheable=False, model_free=True,
                 output_keys=("contract", "result_json", "scalar_result", "receipt_sha256"),
                 output_verifier=_verify_mathematics, contract_revision=_MATH_REVISION),
        ToolSpec("rectangle_cad_preview", "Rectangle CAD preview", "Bounded mm geometry and DXF candidate with verified area/perimeter; no native import or design certification.",
                 "engineering", _handle_cad_preview, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"cad_json": "str"}, durable=True, replay_safe=True, cacheable=False,
                 output_keys=("contract", "geometry", "quantities", "dxf", "receipt_sha256"),
                 output_verifier=_verify_cad_preview, contract_revision=_CAD_REVISION, model_free=True),
        ToolSpec("dc_sweep_report", "DC power scenario report", "At most eight supplied current scenarios, verified DC arithmetic and safe preview; no design certification.",
                 "engineering", _handle_scenario_report, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"scenario_json": "str"}, durable=True, replay_safe=True, cacheable=False,
                 output_keys=("contract", "scenarios", "report", "receipt_sha256"),
                 output_verifier=_verify_scenario_report, contract_revision=_SCENARIO_REVISION, model_free=True),
        ToolSpec("engineering_calculate", "Bounded engineering calculation", "Exact metric prefixes or DC watts from volts/amperes; no design certification.",
                 "engineering", _handle_engineering, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"engineering_json": "str"}, durable=True, replay_safe=True, cacheable=False,
                 output_keys=("contract", "quantity", "arithmetic", "receipt_sha256"),
                 output_verifier=_verify_engineering, contract_revision=_ENGINEERING_REVISION, model_free=True),
        ToolSpec("repository_inspect", "Read-only repository inspection", "Selected approved-file metadata; no source export or execution.",
                 "engineering", _handle_repository_inspection, permission_key="supervised_maintenance_read_code",
                 requires_confirmation=True, input_schema={"inspection_json": "str"},
                 durable=True, replay_safe=True, cacheable=False, model_free=True,
                 output_keys=("contract", "repository_id", "head", "approval_sha256", "files", "receipt_sha256"),
                 output_verifier=_verify_repository_inspection, verifier_uses_db=True,
                 contract_revision=_INSPECTION_REVISION),
        ToolSpec("report_preview", "Markdown/CSV report preview", "Bounded supplied text and verified decimal cells; no export.",
                 "report", _handle_report_preview, permission_key="code_execution", requires_confirmation=True,
                 input_schema={"report_json": "str"}, durable=True, replay_safe=True, cacheable=False,
                 output_keys=("contract", "markdown", "csv", "provenance", "receipt_sha256"),
                 output_verifier=_verify_report_preview, contract_revision=_REPORT_REVISION, model_free=True),
        ToolSpec("decimal_calculate", "Bounded decimal calculation", "Pure decimal-l0/1 receipt; no arbitrary code.",
                 "mathematics", _handle_decimal, permission_key="code_execution",
                 input_schema={"operation": "str", "left": "str", "right": "str"},
                 durable=True, replay_safe=True, cacheable=False,
                 output_keys=("contract", "request", "policy", "result", "inexact", "rounded",
                              "implementation_revision", "input_sha256", "receipt_sha256"),
                 output_verifier=_verify_decimal, contract_revision=_DECIMAL_REVISION,
                 model_free=True),
        ToolSpec("atlas_search", "Atlas memory search", "Search Atlas memory.", "memory", action_system._handle_search_atlas, input_schema={"query": "str"}),
        ToolSpec(
            "previous_conversation_search",
            "Previous conversation search",
            "Search previous conversations.",
            "memory",
            action_system._handle_search_conversations,
            input_schema={"query": "str"},
        ),
        ToolSpec("library_search", "Library search", "Search Library files.", "library", action_system._handle_summarize_file, permission_key="file_read", input_schema={"library_item_id": "str"}),
        ToolSpec("wiki_search", "Wikipedia search", "Search Wikipedia.", "web", action_system._handle_search_wiki, permission_key="wiki_search", input_schema={"query": "str"}),
        ToolSpec("rss_search", "RSS search", "Search configured RSS feeds.", "web", action_system._handle_search_rss, permission_key="rss_search", input_schema={"query": "str"}),
        ToolSpec("web_search", "Web search", "Search the web via SearXNG.", "web", action_system._handle_search_web, permission_key="web_search", input_schema={"query": "str"}),
        ToolSpec("create_task", "Create task", "Create a new task.", "task", action_system._handle_create_task, permission_key="action_create_task", input_schema={"title": "str"}, durable=True, output_keys=("task_id",)),
        ToolSpec("create_project", "Create project", "Create a new project.", "project", action_system._handle_create_project, permission_key="action_create_project", input_schema={"title": "str"}),
        ToolSpec(
            "create_schedule_item", "Create schedule item", "Add a reminder/schedule item.", "schedule", action_system._handle_add_reminder, permission_key="action_schedule_reminder", input_schema={"title": "str"}
        ),
        ToolSpec("create_knowledge_item", "Create knowledge item", "Create a Knowledge Vault note.", "report", action_system._handle_create_knowledge_note, input_schema={"title": "str"}),
        ToolSpec(
            "summarize_conversation", "Summarize conversation", "Summarize a conversation.", "report", action_system._handle_create_conversation_summary, input_schema={"conversation_id": "str"}
        ),
        ToolSpec(
            "create_release_check",
            "Create release check",
            "Seed the standard release checklist.",
            "release",
            action_system._handle_run_release_checklist,
            risk_level="medium",
            permission_key="release_build_commands",
            input_schema={"release_id": "str"},
        ),
        ToolSpec("generate_claude_prompt", "Generate Claude Code prompt", "Prepare a structured Claude Code prompt.", "report", action_system._handle_prepare_claude_prompt, input_schema={"task_description": "str"}, durable=True, replay_safe=True, cacheable=True, output_keys=("prompt",)),
        ToolSpec(
            "camera_capture_placeholder",
            "Camera capture (placeholder)",
            "Foundation placeholder — camera capture is not implemented yet.",
            "camera",
            _camera_capture_placeholder,
            permission_key="camera_input",
        ),
        ToolSpec(
            "voice_input_placeholder",
            "Voice input (placeholder)",
            "Foundation placeholder — voice input runs client-side in the browser.",
            "voice",
            _voice_input_placeholder,
            permission_key="voice_input",
        ),
        ToolSpec("project_search", "Project search", "Search active projects by title.", "project", _handle_project_search, input_schema={"query": "str"}, durable=True, replay_safe=True, output_keys=("projects",)),
        ToolSpec("task_search", "Task search", "Search open tasks by title.", "task", _handle_task_search, input_schema={"query": "str"}, durable=True, replay_safe=True, output_keys=("tasks",)),
    ]
}


def ensure_registered(db: Session) -> None:
    """Idempotent — upserts TOOLS into the tool_definitions table. Same
    rationale as action_system.ensure_registered()."""
    existing = {t.tool_name for t in db.query(ToolDefinition).all()}
    for tool in TOOLS.values():
        if tool.tool_name in existing:
            continue
        db.add(
            ToolDefinition(
                tool_name=tool.tool_name,
                display_name=tool.display_name,
                description=tool.description,
                category=tool.category,
                risk_level=tool.risk_level,
                requires_confirmation=tool.requires_confirmation,
                permission_key=tool.permission_key,
                enabled=tool.enabled_by_default,
            )
        )
    db.commit()


def list_tools(db: Session) -> list[ToolDefinition]:
    ensure_registered(db)
    return db.query(ToolDefinition).order_by(ToolDefinition.category, ToolDefinition.tool_name).all()


def list_runs(db: Session, limit: int = 50) -> list[ToolRun]:
    return db.query(ToolRun).order_by(ToolRun.created_at.desc()).limit(limit).all()


def authorization_error(db: Session, tool_name: str, confirm: bool = False) -> str | None:
    """Shared fresh permission boundary for execution AND cached replay."""
    db.expire_all()
    state = current_execution()
    if state is not None:
        try:
            state.check_owner_stop()
        except DispatchBlocked:
            return "Owner stop blocks this execution context."
    stop = permission_center.get_permission(db, "run_execution")
    if stop is not None and stop.level != "allowed":
        return "Owner stop is active; new tool dispatch is blocked."
    spec = TOOLS.get(tool_name)
    definition = db.query(ToolDefinition).filter(ToolDefinition.tool_name == tool_name).first()
    if spec is None or definition is None:
        return "Unknown tool"
    if not definition.enabled:
        return "This tool is currently disabled."
    policy = permission_center.check(db, spec.permission_key)
    if not policy.allowed:
        return policy.reason
    if (policy.needs_confirmation or spec.requires_confirmation
            or spec.risk_level in ("high", "destructive")) and not confirm:
        return "This tool requires confirmation before it can run."
    return None


def run_tool(db: Session, tool_name: str, input: dict, confirm: bool = False,
             *, prepared_run_id: str | None = None, deadline: float | None = None) -> ToolRun:
    ensure_registered(db)
    spec = TOOLS.get(tool_name)
    if spec is None:
        raise ValueError(f"Unknown tool '{tool_name}'")
    # Fence admission before a durable claim; a later-created L0 scope must not
    # adopt a post-reset revision for a run claimed before the owner stopped it.
    _, admission_revision = permission_center.run_execution_state(db=db)
    run = db.get(ToolRun, prepared_run_id) if prepared_run_id else ToolRun(
        tool_name=tool_name, status="pending", input_json=input)
    if run is None or run.tool_name != tool_name or run.input_json != input or run.status != "pending":
        raise ValueError("Tool checkpoint does not match pending execution")
    db.add(run)
    reason = authorization_error(db, tool_name, confirm)
    if reason:
        run.status, run.error_summary = "blocked", reason
        db.commit()
        return run
    if prepared_run_id:
        claimed = db.query(ToolRun).filter(ToolRun.id == run.id, ToolRun.status == "pending").update(
            {ToolRun.status: "running"}, synchronize_session=False)
        if claimed != 1:
            db.rollback()
            raise ValueError("Tool execution already claimed")
    else:
        run.status = "running"
    db.commit()  # durable BEFORE entering a handler, including handlers that commit
    db.refresh(run)
    if deadline is not None and time.time() >= deadline:
        run.status, run.error_summary = "blocked", "deadline_exceeded"
        db.commit()
        return run
    try:
        with _tool_execution_scope(spec, db), _run_scope(run.id):
            if spec.model_free or prepared_run_id:
                check_execution_deadline()
            reason = authorization_error(db, tool_name, confirm)
            if reason:
                raise ValueError(reason)
            if permission_center.run_execution_state(db=db)[1] != admission_revision:
                raise ValueError("Owner stop changed after tool admission")
            output = spec.handler(db, input)
            if not output_verified(spec, input, output, db=db, trusted_run_id=run.id):
                raise ValueError("Tool output failed semantic verification")
            if spec.model_free or prepared_run_id:
                check_execution_deadline()
                if deadline is not None and time.time() >= deadline:
                    raise ValueError("deadline_exceeded")
        run.status = "completed"
        run.output_json = output
        if (prepared_run_id or spec.output_verifier is not None) and isinstance(output, dict) and output.get("available") is not False and all(k in output for k in spec.output_keys):
            from app.services.skill_execution import digest
            run.verified_output_hash = digest(output)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        run = db.get(ToolRun, run.id)
        run.status = "failed"
        run.error_summary = type(exc).__name__ if prepared_run_id else action_system._clean_error(exc)
    run.completed_at = _now()
    db.commit()
    db.refresh(run)
    return run
