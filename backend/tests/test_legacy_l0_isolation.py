"""Legacy Task13 L0 scopes preserve the reasoning caller; no real model transport."""
import copy
import time
from dataclasses import replace

import pytest

from app.models import Plan, Task, ToolRun
from app.providers.base import DispatchBlocked, current_execution, execution_scope, model_dispatch
from app.services import skill_execution as ex
from app.services import tool_registry as registry
from tests.test_skill_execution import prepared


def _snapshot(parent):
    return (parent.max_calls, parent.deadline, parent.token_budget, parent.cost_budget,
            copy.deepcopy(parent.attempts), copy.deepcopy(parent.embeddings),
            parent.blocked_reason, parent.bind, parent.recovery)


@pytest.mark.parametrize("outcome", ["success", "failure", "cancel"])
def test_legacy_parent_state_unchanged(db_session, monkeypatch, outcome):
    old = registry.TOOLS["generate_claude_prompt"]
    selected = []

    def handler(db, request):
        selected.append(current_execution())
        if outcome == "failure":
            raise ValueError("synthetic failure")
        if outcome == "cancel":
            db.get(Plan, selected_plan[0]).status = "cancelled"
            db.commit()
        return old.handler(db, request)

    selected_plan = []
    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=handler))
    _, plan, _ = prepared(db_session)
    selected_plan.append(plan.id)
    with execution_scope(max_calls=3, latency_ms=600000, db=db_session) as parent:
        with model_dispatch("ollama", "synthetic-prior-call"):
            pass  # Accounting only; no provider, socket or native inference.
        parent.embeddings.append({"operation": "synthetic_observed_encode"})
        parent.token_budget, parent.cost_budget = 91, 0
        parent.recovery = object()  # L0 must not replace or invoke this observer.
        parent.blocked_reason = "synthetic-prior-denial"
        before = _snapshot(parent)
        if outcome == "cancel":
            with pytest.raises(ValueError, match="ownership"):
                ex.resume(db_session, plan.id)
            assert db_session.get(Plan, plan.id).status == "cancelled"
        else:
            result = ex.resume(db_session, plan.id)
            assert result["status"] == ("completed" if outcome == "success" else "blocked")
        assert current_execution() is parent
        assert _snapshot(parent) == before
        assert selected[0] is not parent and selected[0].max_calls == 0
        assert selected[0].deadline <= before[1]
    assert db_session.query(ToolRun).count() == 1


def test_legacy_child_model_denial_preserves_remaining_parent_allowance(db_session, monkeypatch):
    old = registry.TOOLS["generate_claude_prompt"]
    states, transports = [], []

    def forbidden(db, request):
        states.append(current_execution())
        with model_dispatch("ollama", "synthetic-forbidden-call"):
            transports.append(True)
        return {"prompt": "unreachable"}

    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=forbidden))
    _, plan, _ = prepared(db_session)
    with execution_scope(max_calls=2, latency_ms=600000, db=db_session) as parent:
        with model_dispatch("ollama", "synthetic-first-call"):
            pass
        before = _snapshot(parent)
        result = ex.resume(db_session, plan.id)
        assert result["stop_reason"] == "tool_failed_or_unverified"
        assert _snapshot(parent) == before
        assert states[0] is not parent and states[0].max_calls == 0
        assert states[0].attempts == [] and transports == []
        assert states[0].blocked_reason == "max_model_calls reached"
        with model_dispatch("ollama", "synthetic-last-call"):
            pass
        assert len(parent.attempts) == 2
        with pytest.raises(DispatchBlocked, match="max_model_calls"):
            with model_dispatch("ollama", "synthetic-over-cap"):
                pytest.fail("exhausted parent entered transport")
        assert len(parent.attempts) == 2


@pytest.mark.parametrize("max_calls,spent", [(0, 0), (1, 1)])
def test_pure_l0_does_not_enlarge_zero_or_exhausted_parent(db_session, max_calls, spent):
    _, plan, _ = prepared(db_session)
    with execution_scope(max_calls=max_calls, db=db_session) as parent:
        if spent:
            with model_dispatch("ollama", "synthetic-spent-call"):
                pass
        before = _snapshot(parent)
        assert ex.resume(db_session, plan.id)["status"] == "completed"
        assert _snapshot(parent) == before
        with pytest.raises(DispatchBlocked):
            with model_dispatch("ollama", "synthetic-over-cap"):
                pytest.fail("zero/exhausted parent entered transport")
        assert len(parent.attempts) == spent


def test_expired_parent_deadline_prevents_handler_without_poisoning_state(db_session, monkeypatch):
    old = registry.TOOLS["generate_claude_prompt"]
    called = []

    def handler(db, request):
        called.append(True)
        return old.handler(db, request)

    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=handler))
    _, plan, _ = prepared(db_session)
    with execution_scope(max_calls=2, latency_ms=0, db=db_session) as parent:
        before = _snapshot(parent)
        assert ex.resume(db_session, plan.id)["status"] == "blocked"
        assert _snapshot(parent) == before
        assert called == []


def test_recovery_reuses_receipt_and_original_deadline_without_parent_mutation(db_session, monkeypatch):
    _, plan, _ = prepared(db_session)
    original_deadline = plan.execution_json["deadline"]
    assert ex.resume(db_session, plan.id)["status"] == "completed"
    with execution_scope(max_calls=2, latency_ms=600000, db=db_session) as parent:
        before = _snapshot(parent)
        assert ex.resume(db_session, plan.id)["status"] == "completed"
        assert _snapshot(parent) == before
        monkeypatch.setattr(ex.time, "time", lambda: original_deadline + 1)
        assert ex.resume(db_session, plan.id)["stop_reason"] == "deadline_exceeded"
        assert _snapshot(parent) == before
    assert db_session.get(Plan, plan.id).execution_json["deadline"] == original_deadline
    assert db_session.query(ToolRun).count() == 1


def test_isolated_helper_keeps_long_plan_deadline_and_restores_parent(db_session):
    with execution_scope(max_calls=4, latency_ms=900000, db=db_session) as parent:
        before = _snapshot(parent)
        start = time.monotonic()
        with registry.l0_execution_scope(db_session, latency_ms=300000) as child:
            assert child is not parent and child.max_calls == 0
            assert start + 299 <= child.deadline <= start + 301
            assert child.deadline <= parent.deadline
        assert current_execution() is parent and _snapshot(parent) == before


def test_composed_revision_remains_exactly_compatible():
    assert ex._composition_revision() == "6935551e11eedd7a9ecdd10b425367f41c93077ca23b6f57289f33872d7e6244"



def test_legacy_effect_completed_after_parent_deadline_remains_ambiguous(db_session, monkeypatch):
    old = registry.TOOLS["create_task"]
    expire = []
    cutoff = []
    original_clock = time.monotonic

    def clock():
        return cutoff[0] + 1 if expire else original_clock()

    def handler(db, request):
        output = old.handler(db, request)  # Actual isolated SQL write has completed.
        expire.append(True)
        return output

    monkeypatch.setattr(time, "monotonic", clock)
    monkeypatch.setitem(registry.TOOLS, old.tool_name, replace(old, handler=handler))
    _, plan, _ = prepared(db_session, tool="create_task")
    deadline = plan.execution_json["deadline"]
    with execution_scope(max_calls=3, latency_ms=600000, db=db_session) as parent:
        cutoff.append(parent.deadline)
        before = _snapshot(parent)
        assert ex.resume(db_session, plan.id)["stop_reason"] == "tool_failed_or_unverified"
        assert _snapshot(parent) == before
        run = db_session.query(ToolRun).one()
        assert run.status == "failed" and run.output_json is None
        assert db_session.query(Task).count() == 1
        assert ex.resume(db_session, plan.id)["stop_reason"] == "ambiguous_side_effect_requires_resolution"
        assert _snapshot(parent) == before
    assert db_session.query(Task).count() == db_session.query(ToolRun).count() == 1
    assert db_session.get(Plan, plan.id).execution_json["deadline"] == deadline
