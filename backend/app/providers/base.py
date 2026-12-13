import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

_LOCAL_INFERENCE = frozenset({"ollama", "local_whisper"})


class DispatchBlocked(RuntimeError):
    """Pre-dispatch budget denial; never a provider outage or retry signal."""


@dataclass
class ExecutionState:
    max_calls: int = 6
    deadline: float = field(default_factory=lambda: time.monotonic() + 120)
    token_budget: int | None = None
    cost_budget: float | None = None
    bind: object | None = field(default=None, repr=False)
    attempts: list[dict] = field(default_factory=list)
    embeddings: list[dict] = field(default_factory=list)
    blocked_reason: str | None = None
    lock: object = field(default_factory=threading.Lock, repr=False)
    recovery: object | None = field(default=None, repr=False)
    stop_revision: str | None = None

    def check_owner_stop(self):
        from app.services.permission_center import run_execution_state

        try:
            allowed, revision = run_execution_state(self.bind)
        except Exception:
            self.blocked_reason = "owner stop state unavailable"
            raise DispatchBlocked(self.blocked_reason) from None
        if not allowed or (self.stop_revision is not None and revision != self.stop_revision):
            self.blocked_reason = "owner_stop_requested"
            raise DispatchBlocked(self.blocked_reason)
        self.stop_revision = revision

    def reserve(self, provider, model, operation, cloud_text=None):
        from app.config import get_settings
        from app.usage import release_request, reserve_request

        with self.lock:
            self.check_owner_stop()
            reason = self.blocked_reason
            if reason is None and time.monotonic() >= self.deadline:
                reason = "latency_budget_ms exceeded"
            if reason is None and len(self.attempts) >= self.max_calls:
                reason = "max_model_calls reached"
            if reason is None and self.token_budget is not None:
                reason = "token_budget cannot be enforced with available tokenizer"
            if reason is None and self.cost_budget is not None and provider not in _LOCAL_INFERENCE:
                reason = "cost_budget cannot be enforced for unknown cloud billing"
            if reason:
                self.blocked_reason = reason
                raise DispatchBlocked(reason)
            # Reservation uses the existing SQL usage ledger, atomically. A
            # quota/storage failure prevents transport, rather than failing open.
            if self.bind is not None and provider not in _LOCAL_INFERENCE:
                limit = get_settings().azure_daily_request_limit if provider == "azure" else None
                try:
                    reserved = reserve_request(self.bind, provider, limit)
                except Exception:
                    self.blocked_reason = "usage reservation unavailable"
                    raise DispatchBlocked(self.blocked_reason) from None
                if not reserved:
                    self.blocked_reason = "provider daily request limit reached"
                    raise DispatchBlocked(self.blocked_reason)
            elif provider == "azure" and get_settings().azure_daily_request_limit is not None:
                self.blocked_reason = "daily limit requires a usage ledger"
                raise DispatchBlocked(self.blocked_reason)
            try:
                # Recheck after potentially blocking SQL reservation, before
                # transport. A denied reservation is not a physical attempt.
                if time.monotonic() >= self.deadline:
                    self.blocked_reason = "latency_budget_ms exceeded"
                    raise DispatchBlocked(self.blocked_reason)
                if cloud_text is not None:
                    from app.services.permission_center import CloudAuthorizationError, cloud_payload
                    _system, messages = cloud_payload(provider, operation=operation)
                    if messages[0].content != cloud_text:
                        raise CloudAuthorizationError("Cloud payload no longer matches approved owner text")
                if time.monotonic() >= self.deadline:
                    self.blocked_reason = "latency_budget_ms exceeded"
                    raise DispatchBlocked(self.blocked_reason)
                self.check_owner_stop()  # Quota/authority I/O may outlive an acknowledged stop.
            except BaseException:
                if self.bind is not None and provider not in _LOCAL_INFERENCE:
                    release_request(self.bind, provider, reserved)
                raise
            event = {"attempt": len(self.attempts) + 1, "stage": _execution_stage.get(),
                     "provider": provider, "model": model, "operation": operation,
                     "outcome": "dispatched", "duration_ms": None, "usage": "unknown"}
            self.attempts.append(event)
            return event


_execution: ContextVar[ExecutionState | None] = ContextVar("echo_execution", default=None)
_execution_stage: ContextVar[str] = ContextVar("echo_execution_stage", default="model")


def current_execution():
    return _execution.get()


def check_execution_deadline():
    state = _execution.get()
    if state is not None and time.monotonic() >= state.deadline:
        state.blocked_reason = "latency_budget_ms exceeded"
        raise DispatchBlocked(state.blocked_reason)


@contextmanager
def execution_scope(*, state=None, max_calls=6, latency_ms=None, token_budget=None, cost_budget=None, db=None):
    from app.config import get_settings

    existing = _execution.get()
    state = state or existing or ExecutionState(
        max_calls=min(max_calls, 6), deadline=time.monotonic() + (
            latency_ms / 1000 if latency_ms is not None else get_settings().local_model_timeout_seconds),
        token_budget=token_budget, cost_budget=cost_budget, bind=db.get_bind() if db is not None else None)
    with state.lock:
        state.max_calls = min(state.max_calls, max_calls, 6)
        if latency_ms is not None:
            state.deadline = min(state.deadline, time.monotonic() + latency_ms / 1000)
        if token_budget is not None:
            state.token_budget = token_budget if state.token_budget is None else min(state.token_budget, token_budget)
        if cost_budget is not None:
            state.cost_budget = cost_budget if state.cost_budget is None else min(state.cost_budget, cost_budget)
        if state.bind is None and db is not None:
            state.bind = db.get_bind()
        if state.stop_revision is None:
            from app.services.permission_center import run_execution_state

            try:
                _allowed, state.stop_revision = run_execution_state(state.bind, db=db)
            except Exception:
                state.blocked_reason = "owner stop state unavailable"
    token = _execution.set(state)
    try:
        yield state
    finally:
        _execution.reset(token)


@contextmanager
def execution_stage(stage):
    token = _execution_stage.set(stage)
    try:
        yield
    finally:
        _execution_stage.reset(token)


def execution_stream(state, iterator):
    try:
        while True:
            with execution_scope(state=state):
                try:
                    item = next(iterator)
                except StopIteration:
                    return
            yield item
    finally:
        with execution_scope(state=state):
            close = getattr(iterator, "close", None)
            if close:
                close()


@contextmanager
def model_dispatch(provider, model, *, operation="chat", cloud_text=None):
    """Exactly one event per actual SDK/HTTP inference request, not a stage.

    No ContextVar token is held across native streaming yields. A timeout or
    cancellation cannot prove remote compute stopped; usage stays unknown.
    """
    from app.config import get_settings
    from app.core import metrics

    if cloud_text is not None:
        from app.services.permission_center import CloudAuthorizationError, cloud_payload
        _system, permitted = cloud_payload(provider, operation=operation)
        if permitted[0].content != cloud_text:
            raise CloudAuthorizationError("Cloud payload no longer matches approved owner text")
    state = _execution.get() or ExecutionState(deadline=time.monotonic() + get_settings().local_model_timeout_seconds)
    if state.recovery is not None and provider != "ollama":
        raise DispatchBlocked("Durable recovery only supports local model transports")
    if provider not in _LOCAL_INFERENCE and state.bind is None:
        from app.services.permission_center import disclosure_bind
        state.bind = disclosure_bind()
    event = state.reserve(provider, model, operation, cloud_text)
    if state.recovery is not None:
        event["outcome"] = "reserved_unknown"
        try:
            state.recovery.persist(state)
            if time.monotonic() >= state.deadline:
                raise DispatchBlocked("latency_budget_ms exceeded")
        except BaseException:
            event["outcome"] = "not_dispatched"
            state.attempts.remove(event)
            state.blocked_reason = "durable dispatch checkpoint unavailable or expired"
            try:
                state.recovery.persist(state)
            except Exception:
                pass  # transport was never entered; original failure remains fatal
            # No physical attempt occurred. Failure to store cannot permit transport.
            raise DispatchBlocked(state.blocked_reason) from None
        event["outcome"] = "dispatched"
    started = time.monotonic()
    metrics.increment("physical_model_attempts_total", provider=provider)
    try:
        yield max(0.001, state.deadline - time.monotonic())
    except GeneratorExit:
        event["outcome"] = "cancelled_unknown"
        raise
    except BaseException:
        event["outcome"] = "failed_unknown"
        metrics.increment("model_calls_total", provider=provider, outcome="failure")
        raise
    else:
        if time.monotonic() >= state.deadline:
            event["outcome"] = "completed_late"
            state.blocked_reason = "latency_budget_ms exceeded"
            metrics.increment("model_calls_total", provider=provider, outcome="late")
            raise DispatchBlocked(state.blocked_reason)
        event["outcome"] = "completed"
        metrics.increment("model_calls_total", provider=provider, outcome="success")
    finally:
        event["duration_ms"] = round((time.monotonic() - started) * 1000, 2)
        metrics.record_duration("model_call_duration_ms", event["duration_ms"], provider=provider)
        if time.monotonic() >= state.deadline and not state.blocked_reason:
            state.blocked_reason = "latency_budget_ms exceeded"
        if state.recovery is not None:
            state.recovery.persist(state)
        if event["outcome"] == "completed":
            state.check_owner_stop()


def observe_embedding_function(function_class, **kwargs):
    """Observe existing encode operations; retain name/config/model/index identity.

    Embeddings are not charged to the generative-call limit: stopping an Atlas
    mirror write halfway through would violate its existing continuity contract.
    """
    function = function_class(**kwargs)

    class Observed(type(function)):
        def __call__(self, input):
            from app.core import metrics

            state = _execution.get()
            event = {"operation": "embedding", "outcome": "dispatched", "batch_items": len(input)}
            if state is not None:
                with state.lock:
                    state.embeddings.append(event)
            metrics.increment("physical_embedding_operations_total")
            try:
                output = super().__call__(input)
            except BaseException:
                event["outcome"] = "failed_unknown"
                raise
            event["outcome"] = "completed"
            return output

    function.__class__ = Observed
    return function

_FULL_ENVELOPE_RE = re.compile(
    r"REASONING:\s*(.*?)\s*ANSWER:\s*(.*?)\s*MEMORY:\s*(.*)", re.DOTALL | re.IGNORECASE
)
_TRACE_RE = re.compile(r"REASONING:\s*(.*?)\s*ANSWER:\s*(.*)", re.DOTALL | re.IGNORECASE)
_MEMORY_MARKER_RE = re.compile(r"\s*MEMORY:\s*", re.IGNORECASE)


@dataclass
class ChatResult:
    text: str
    reasoning: str | None
    memory_json: str | None = None
    # "complete" | "partial" | "missing" | "malformed" — see split_reasoning_and_answer()
    # and app/envelope_stream.py for how this is computed. Never inferred beyond what
    # the raw text actually contains; a "missing"/"malformed" result never has a
    # fabricated `reasoning` value — it's always None in that case.
    envelope_status: str = "missing"
    envelope_degradation_reason: str | None = None

    @property
    def reasoning_available(self) -> bool:
        return bool(self.reasoning)

    @property
    def memory_block_available(self) -> bool:
        return self.memory_json is not None


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str
    # (mime_type, raw_bytes) pairs — only meaningful on a user message, and only a
    # provider with real vision support (currently just Gemini) does anything with
    # this; others simply ignore it and rely on the text content alone.
    images: list[tuple[str, bytes]] | None = None


def split_reasoning_and_answer(raw: str) -> ChatResult:
    """Persona.py asks every model to emit a `REASONING: ... ANSWER: ... MEMORY: ...`
    envelope (the MEMORY section is optional/older-format-compatible).

    This lets us surface a transparent reasoning trace, and opportunistically extract
    an Atlas memory candidate, from the model's own stated output (not hidden
    chain-of-thought, not a second model call) in a provider-agnostic way. Falls back
    gracefully through two-part envelope, then raw-text-as-answer, if the model didn't
    follow the format — small/local models often don't.
    """
    stripped = raw.strip()

    match = _FULL_ENVELOPE_RE.match(stripped)
    if match:
        reasoning, answer, memory = match.groups()
        return ChatResult(
            text=answer.strip(),
            reasoning=reasoning.strip(),
            memory_json=memory.strip(),
            envelope_status="complete",
        )

    match = _TRACE_RE.match(stripped)
    if match:
        reasoning, answer = match.groups()
        return ChatResult(
            text=answer.strip(),
            reasoning=reasoning.strip(),
            envelope_status="partial",
            envelope_degradation_reason="Model provided REASONING and ANSWER but no MEMORY: block.",
        )

    # Model answered directly with no REASONING:/ANSWER: prefix at all, but may still
    # have appended a MEMORY: block per its instructions (persona.py). Truncate at that
    # marker so the raw JSON never reaches the displayed/saved answer.
    marker = _MEMORY_MARKER_RE.search(stripped)
    if marker:
        return ChatResult(
            text=stripped[: marker.start()].strip(),
            reasoning=None,
            memory_json=stripped[marker.end() :].strip(),
            envelope_status="malformed",
            envelope_degradation_reason=(
                "Model answered directly without a REASONING:/ANSWER: prefix, but attempted "
                "a MEMORY: block afterward — reasoning is unavailable for this reply."
            ),
        )

    return ChatResult(
        text=stripped,
        reasoning=None,
        envelope_status="missing",
        envelope_degradation_reason=(
            "Model did not return the expected REASONING:/ANSWER:/MEMORY: envelope — "
            "reasoning is unavailable for this reply."
        ),
    )


class ModelProvider(ABC):
    name: str
    label: str

    @abstractmethod
    def available(self) -> tuple[bool, str | None]:
        """Return (is_available, reason_if_not)."""

    @abstractmethod
    def chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> ChatResult:
        """`model` is an optional per-call override of whichever model this
        provider would otherwise use — only OllamaProvider currently honors
        it (see app/services/local_model_router.py's role-based routing);
        cloud providers ignore it and keep using their configured model,
        since role-based local routing has no cloud equivalent in v1."""

    def stream_chat(self, system_prompt: str, messages: list[ChatMessage], model: str | None = None) -> Iterator[str]:
        """Yield raw reply text as it becomes available, for POST /api/chat/stream.
        Default: no real token-level streaming — call the existing non-streaming
        chat() and re-emit its already-parsed result as one chunk, reconstructed
        into the same REASONING:/ANSWER:/MEMORY: shape so the caller's envelope
        parser (app/envelope_stream.py) re-derives the same text/reasoning/memory
        AND the same envelope_status — never inventing markers the model didn't
        actually produce. Providers with a cheap native streaming transport
        override this for real incremental delivery (currently just Ollama)."""
        result = self.chat(system_prompt, messages, model=model)
        if result.envelope_status == "missing":
            # No envelope at all originally — don't fabricate REASONING:/MEMORY:
            # markers that were never in the model's output; yielding the raw
            # answer text lets the receiving parser correctly re-derive "missing"
            # too, instead of a fake "complete" classification.
            yield result.text
            return
        reasoning_part = result.reasoning if result.reasoning is not None else ""
        lines = [f"REASONING: {reasoning_part}", f"ANSWER: {result.text}"]
        if result.memory_json is not None:
            # Omitted (not "MEMORY: NONE") when the model never produced a MEMORY:
            # block at all — collapsing that into "NONE" would make the receiving
            # parser think the model explicitly said "nothing to remember", which
            # is a different, meaningful diagnostic state (see memory_extraction.py).
            lines.append(f"MEMORY: {result.memory_json}")
        yield "\n".join(lines)
