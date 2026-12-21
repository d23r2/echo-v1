"""ECHO Action + Reliability Core v1 — Safety and Permission Center.

Single shared local-device policy (no multi-user auth in this milestone —
see CLAUDE.md/the milestone spec's explicit exclusion). Every permission_key
below is checked by both action_system.py and tool_registry.py before a
side-effecting action/tool is allowed to run at all.
"""

import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import PermissionSetting


class CloudAuthorizationError(PermissionError):
    """A policy denial, never a provider failure or permission to retry."""


@dataclass(frozen=True)
class CloudDisclosure:
    bind: object = field(repr=False)
    user_text: str = field(repr=False)
    providers: frozenset[str]
    expires: float
    operation: str = "chat"


_cloud_disclosure: ContextVar[CloudDisclosure | None] = ContextVar("echo_cloud_disclosure", default=None)


def disclosure_bind():
    consent = _cloud_disclosure.get()
    return consent.bind if consent is not None else None


def require_local_model_endpoint(url):
    """A provider named 'ollama' must not silently become a remote disclosure."""
    import ipaddress
    from urllib.parse import urlsplit

    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        local = host in {"localhost", "host.docker.internal", "gateway.docker.internal"}
        if not local:
            local = ipaddress.ip_address(host).is_loopback
        valid = local and parsed.scheme in {"http", "https"} and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
    except ValueError:
        valid = False
    if not valid:
        raise CloudAuthorizationError("Ollama endpoint is not an approved local target")


def disclosure_for(db, user_text, *, confirmed=False, providers=(), privacy_level="local_only", operation="chat"):
    """Only authenticated owner entry points create request-local consent.

    Consent is for the exact owner text and provider set, never the assembled
    private local prompt. No authority can come from retrieved/model content.
    """
    if not confirmed or privacy_level != "cloud_ok" or not providers:
        return None
    allowed = {"anthropic", "openai", "grok", "gemini", "azure"}
    if not set(providers).issubset(allowed):
        raise CloudAuthorizationError("Unknown cloud disclosure target")
    return CloudDisclosure(db.get_bind(), user_text, frozenset(providers), time.monotonic() + 120, operation)


@contextmanager
def disclosure_scope(disclosure):
    token = _cloud_disclosure.set(disclosure)
    try:
        yield
    finally:
        _cloud_disclosure.reset(token)


def scoped_stream(disclosure, iterator):
    """Set/reset per next(), never leave a ContextVar token across a yield."""
    try:
        while True:
            with disclosure_scope(disclosure):
                try:
                    item = next(iterator)
                except StopIteration:
                    return
            yield item
    finally:
        with disclosure_scope(disclosure):
            close = getattr(iterator, "close", None)
            if close:
                close()


def cloud_payload(provider, _local_system=None, _local_messages=None, *, operation="chat"):
    """The mandatory boundary immediately before each cloud model transport.

    Local prompt/history/Atlas/persona/file material is deliberately discarded.
    This increment permits only the approved owner's exact text, not uploads.
    """
    from app.config import get_settings
    from app.persona import BEHAVIOR_DIRECTIVES
    from app.providers.base import ChatMessage
    from app.services.memory_privacy import can_export, classify_sensitivity

    settings = get_settings()
    consent = _cloud_disclosure.get()
    if (not settings.cloud_fallback_enabled or settings.local_only_auto_routing
            or consent is None or provider not in consent.providers
            or consent.operation != operation or time.monotonic() >= consent.expires):
        raise CloudAuthorizationError("Cloud disclosure is not authorized")
    # Fresh read session: no stale identity-map permission and no retained
    # request Session crossing streaming worker threads.
    with Session(consent.bind) as policy_db:
        decision = check(policy_db, "cloud_api_use")
        if not decision.allowed:
            raise CloudAuthorizationError("Cloud disclosure permission is disabled")
        if operation == "image" and not check(policy_db, "image_generation").allowed:
            raise CloudAuthorizationError("Image generation permission is disabled")
    if any(getattr(m, "images", None) for m in _local_messages or ()):
        raise CloudAuthorizationError("Upload disclosure is not authorized")
    if not can_export(classify_sensitivity(consent.user_text)):
        raise CloudAuthorizationError("Sensitive content cannot be disclosed")
    settings = get_settings()
    if (time.monotonic() >= consent.expires or not settings.cloud_fallback_enabled
            or settings.local_only_auto_routing or _cloud_disclosure.get() is not consent):
        raise CloudAuthorizationError("Cloud authorization expired or changed before dispatch")
    return "You are Echo.\n" + BEHAVIOR_DIRECTIVES, [ChatMessage(role="user", content=consent.user_text)]

# key -> (default level, description, risk_level). Levels: allowed | ask_first | disabled.
DEFAULT_PERMISSIONS: list[dict] = [
    {
        "key": "memory_write",
        "level": "ask_first",
        "risk_level": "medium",
        "description": "Saving a new Atlas memory candidate. Matches the existing memory-candidate review flow — nothing is ever written to Atlas directly.",
    },
    {
        "key": "action_create_task",
        "level": "allowed",
        "risk_level": "low",
        "description": "Creating a new task via chat or the Action Center.",
    },
    {
        "key": "action_update_task",
        "level": "ask_first",
        "risk_level": "low",
        "description": "Changing an existing task's status, due date, or details.",
    },
    {
        "key": "action_create_project",
        "level": "allowed",
        "risk_level": "low",
        "description": "Creating a new project via chat or the Action Center.",
    },
    {
        "key": "action_schedule_reminder",
        "level": "allowed",
        "risk_level": "low",
        "description": "Adding a reminder or schedule item.",
    },
    {
        "key": "web_search",
        "level": "allowed",
        "risk_level": "low",
        "description": "No-billing web search via SearXNG. Has no effect unless WEB_SEARCH_ENABLED is also configured — this only controls whether ECHO is allowed to use it when it is.",
    },
    {
        "key": "wiki_search",
        "level": "allowed",
        "risk_level": "low",
        "description": "Free Wikipedia lookups for background/stable facts.",
    },
    {
        "key": "rss_search",
        "level": "allowed",
        "risk_level": "low",
        "description": "Reading configured RSS feeds for current headlines.",
    },
    {
        "key": "cloud_api_use",
        "level": "disabled",
        "risk_level": "medium",
        "description": "Falling back to a paid/cloud model provider. Disabled by default — ECHO is local-first and this only matters if you've also configured a cloud API key and CLOUD_FALLBACK_ENABLED.",
    },
    {
        "key": "file_read",
        "level": "ask_first",
        "risk_level": "medium",
        "description": "Reading a Library file's contents for summarization or search.",
    },
    {
        "key": "file_write",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Writing or modifying a file on disk.",
    },
    {
        "key": "code_execution",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Running a shell/build command. No action in this milestone actually executes code — this exists so a future one is safe by default.",
    },
    {
        "key": "release_build_commands",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Recording or running release/build checks (pytest, npm build, APK/Tauri builds).",
    },
    {
        "key": "voice_input",
        "level": "allowed",
        "risk_level": "low",
        "description": ("On-device browser recognition fills an editable draft. If laptop transcription is enabled, "
                        "each recording is sent only when you choose to transcribe it. Echo keeps no recording."),
    },
    {
        "key": "voice_output",
        "level": "allowed",
        "risk_level": "low",
        "description": "Reading ECHO's replies aloud using the browser's built-in text-to-speech.",
    },
    {
        "key": "camera_input",
        "level": "ask_first",
        "risk_level": "medium",
        "description": "Using the device camera to capture an image for ECHO to look at. No image is stored or sent anywhere without a separate, explicit approval at capture time.",
    },
    {
        "key": "image_generation",
        "level": "disabled",
        "risk_level": "medium",
        "description": "Generating images. Only has an effect if an image provider is actually configured (see IMAGE_PROVIDER) — disabled by default since this often means a paid API.",
    },
    {
        "key": "delete_archive_data",
        "level": "ask_first",
        "risk_level": "destructive",
        "description": "Archiving or deleting a project, task, knowledge item, or memory. Always soft-archive, never a hard delete, regardless of this setting.",
    },
    {
        "key": "self_modification_propose",
        "level": "allowed",
        "risk_level": "low",
        "description": "Drafting a supervised self-modification proposal or submitting a patch revision for review. Creates database rows only — no file on disk is touched by this step.",
    },
    {
        "key": "self_modification_sandbox_run",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Running a self-modification proposal's patch and verification checks inside an isolated git worktree sandbox. Also requires SELF_MODIFICATION_SANDBOX_ENABLED.",
    },
    {
        "key": "self_modification_approve",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Recording an explicit simulated-human review decision for one exact patch hash. Approval wording is verified again by the self-modification governance service.",
    },
    {
        "key": "self_modification_deploy",
        "level": "disabled",
        "risk_level": "destructive",
        "description": "Applying an approved self-modification patch to an isolated local branch. Disabled by default — also requires SELF_MODIFICATION_DEPLOYMENT_ENABLED, which is off by default and out of scope for production deployment entirely.",
    },
    {
        "key": "self_modification_rollback",
        "level": "allowed",
        "risk_level": "high",
        "description": "Removing a self-modification deployment worktree and its isolated local branch. Remains available while the kill switch is active.",
    },
    {
        "key": "self_modification_kill_switch",
        "level": "ask_first",
        "risk_level": "destructive",
        "description": "Activating or resetting the self-modification emergency stop. Reset is Founder-only and requires a reason; role labels are simulated in this single-user app.",
    },
    {
        "key": "supervised_maintenance_register_repository",
        "level": "ask_first",
        "risk_level": "high",
        "description": "Registering or reconfiguring an approved repository for Supervised Maintenance read access. Owner-only; never reachable by the model.",
    },
    {
        "key": "supervised_maintenance_read_code",
        "level": "allowed",
        "risk_level": "low",
        "description": "Read-only repository inspection (list/read files, search text, git status/diff) through CodeAccessService, subject to the repository's own approved scope, protected-path/secret checks, and capability mode.",
    },
    {
        "key": "supervised_maintenance_create_analysis",
        "level": "allowed",
        "risk_level": "low",
        "description": "Creating a structured maintenance analysis and its findings. Creates database rows only — no file on disk is touched by this step.",
    },
]

_RUN_EXECUTION_DEFAULT = {
    "key": "run_execution", "level": "allowed", "risk_level": "low",
    "description": "Owner stop latch for registered tools and model dispatch. Allowing new work never revives cancelled runs.",
}
_DEFAULTS_BY_KEY = {p["key"]: p for p in DEFAULT_PERMISSIONS}
_LEGACY_VOICE_INPUT_DESCRIPTION = "Using the browser's speech-to-text to fill the chat input. Runs entirely in your browser — no audio is ever sent to ECHO's backend."


@dataclass(frozen=True)
class PermissionCheck:
    allowed: bool
    needs_confirmation: bool
    reason: str


def list_permissions(db: Session) -> list[PermissionSetting]:
    ensure_defaults(db)
    return db.query(PermissionSetting).order_by(PermissionSetting.permission_key).all()


def ensure_defaults(db: Session) -> None:
    """Idempotent — db.py's init_db() already seeds these at startup, but
    tests that build a fresh in-memory DB per test call this directly."""
    existing = {p.permission_key: p for p in db.query(PermissionSetting).all()}
    voice = existing.get("voice_input")
    if voice is not None and voice.description == _LEGACY_VOICE_INPUT_DESCRIPTION:
        voice.description = _DEFAULTS_BY_KEY["voice_input"]["description"]
    for perm in [*DEFAULT_PERMISSIONS, _RUN_EXECUTION_DEFAULT]:
        if perm["key"] in existing:
            continue
        initial_timestamps = {}
        if perm["key"] == "run_execution":
            from app.models import _now

            # Equal, truthful timestamps identify untouched initial authority.
            # First materialisation must not look like an owner stop/reset.
            initial = _now()
            initial_timestamps = {"created_at": initial, "updated_at": initial}
        db.add(
            PermissionSetting(
                permission_key=perm["key"], level=perm["level"], description=perm["description"], risk_level=perm["risk_level"],
                **initial_timestamps,
            )
        )
    db.commit()


def get_permission(db: Session, key: str) -> PermissionSetting | None:
    return db.query(PermissionSetting).filter(PermissionSetting.permission_key == key).first()


def set_permission_level(db: Session, key: str, level: str, *, _owner_stop: bool = False) -> PermissionSetting:
    if key == "run_execution" and not _owner_stop:
        raise ValueError("Owner stop requires its dedicated stop/confirmed reset control")
    ensure_defaults(db)
    setting = get_permission(db, key)
    if setting is None:
        raise ValueError(f"Unknown permission key '{key}'")
    setting.level = level
    if key == "run_execution":
        from datetime import timedelta

        from app.models import _now

        # A monotonic revision fences old contexts even after a fast stop/reset.
        now = _now().replace(tzinfo=None)
        prior = setting.updated_at.replace(tzinfo=None)
        setting.updated_at = max(now, prior + timedelta(microseconds=1))
    db.commit()
    db.refresh(setting)
    return setting


def run_execution_state(bind=None, *, db=None):
    """Read-only existing permission store; no second stop-state database."""
    from app.db import engine

    def read(session):
        setting = session.query(PermissionSetting).filter_by(permission_key="run_execution").populate_existing().first()
        if setting is None or (setting.level == "allowed" and setting.created_at == setting.updated_at):
            return True, "initial"
        return setting.level == "allowed", f"{setting.level}:{setting.updated_at.isoformat()}"

    if db is not None:
        return read(db)
    with Session(bind if bind is not None else engine) as session:
        return read(session)


def stop_supported_runs(db):
    """Latch first, then cancel only executable Plans and recoverable local runs."""
    from app.models import OrchestrationRun, Plan, _now

    set_permission_level(db, "run_execution", "disabled", _owner_stop=True)
    plans = db.query(Plan).filter(Plan.status.in_(("proposed", "approved", "active", "blocked"))).all()
    count = 0
    for plan in plans:
        if plan.execution_json:
            plan.status = "cancelled"
            count += 1
    runs = db.query(OrchestrationRun).filter(OrchestrationRun.status.in_(("running", "interrupted", "stopped_budget", "stopped_loop", "failed"))).all()
    stopped = 0
    for run in runs:
        if run.recovery_json:
            run.status, run.stop_reason, run.completed_at = "cancelled", "owner_stop_requested", _now()
            stopped += 1
    db.commit()  # Do not clear worker tokens, budgets, deadlines or journals.
    return {"stopped": True, "plans_cancelled": count, "orchestrations_cancelled": stopped,
            "limitation": "Already admitted inference may finish; supported native workers observe cancellation. No automatic replay or undo."}


def check(db: Session, permission_key: str | None) -> PermissionCheck:
    """The one function action_system.py/tool_registry.py actually call.
    A None permission_key means the action/tool has no permission gate at
    all (still subject to its own risk_level confirmation rule)."""
    if permission_key is None:
        return PermissionCheck(allowed=True, needs_confirmation=False, reason="no permission gate")
    setting = get_permission(db, permission_key)
    level = setting.level if setting is not None else _DEFAULTS_BY_KEY.get(permission_key, {}).get("level", "ask_first")
    if level == "disabled":
        return PermissionCheck(allowed=False, needs_confirmation=False, reason=f"'{permission_key}' is disabled in the Permission Center")
    if level == "ask_first":
        return PermissionCheck(allowed=True, needs_confirmation=True, reason=f"'{permission_key}' requires confirmation")
    return PermissionCheck(allowed=True, needs_confirmation=False, reason=f"'{permission_key}' is allowed")
