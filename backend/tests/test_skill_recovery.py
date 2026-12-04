"""Crash/restart tests use fresh child processes and synthetic temporary SQLite."""

import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Plan, Task, ToolRun, _now
from app.services import skill_execution as ex
from tests.test_skill_execution import prepared

CHILD = r'''
import json, os, sys
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.models import ToolRun
from app.services import skill_execution as ex, tool_registry as registry
engine = create_engine(sys.argv[1])
mode = sys.argv[3]
original = registry.run_tool
def crash(db, tool, inputs, confirm=False, *, prepared_run_id=None, deadline=None):
    if mode == "completed":
        original(db, tool, inputs, confirm, prepared_run_id=prepared_run_id, deadline=deadline)
    else:
        # Inject the exact durable window: effect committed, terminal receipt absent.
        run = db.get(ToolRun, prepared_run_id)
        run.status = "running"
        db.commit()
        registry.TOOLS[tool].handler(db, inputs)
    os._exit(23)
if mode != "resume":
    registry.run_tool = crash
with Session(engine) as db:
    print(json.dumps(ex.resume(db, sys.argv[2])), flush=True)
'''


@pytest.mark.parametrize("window", ["completed", "effect"])
def test_real_process_exit_recovers_without_duplicate_write(tmp_path, window):
    url = "sqlite:///" + (tmp_path / "recovery.sqlite3").as_posix()
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _, plan, _ = prepared(db, tool="create_task")
        plan_id = plan.id
    env = {**os.environ, "CLOUD_FALLBACK_ENABLED": "false", "HF_HUB_OFFLINE": "1"}
    child = subprocess.run([sys.executable, "-c", CHILD, url, plan_id, window], env=env,
                           text=True, capture_output=True, timeout=30)
    assert child.returncode == 23, child.stderr
    with Session(engine) as db:
        assert db.query(Task).count() == 1
        plan = db.get(Plan, plan_id)
        assert plan.execution_token is not None  # process died without finally cleanup
        assert plan.execution_lease_until is not None  # reclaim dead process, not edited lease
    restarted = subprocess.run([sys.executable, "-c", CHILD, url, plan_id, "resume"], env=env,
                               text=True, capture_output=True, timeout=30)
    assert restarted.returncode == 0, restarted.stderr
    result = json.loads(restarted.stdout)
    if window == "completed":
        assert result["status"] == "completed"
    else:
        assert result["stop_reason"] == "ambiguous_side_effect_requires_resolution"
    with Session(engine) as db:
        assert db.query(Task).count() == db.query(ToolRun).count() == 1
    engine.dispose()


def test_atomic_claim_and_expired_worker_fence(db_session):
    _, plan, _ = prepared(db_session)
    ex._claim(db_session, plan.id, "first-worker")
    with pytest.raises(ValueError, match="claimed"):
        ex._claim(db_session, plan.id, "second-worker")
    plan = db_session.get(Plan, plan.id)
    plan.execution_lease_until = _now() - timedelta(seconds=1)
    db_session.commit()
    ex._claim(db_session, plan.id, "second-worker")
    with pytest.raises(ValueError, match="lease expired"):
        ex._reserve_owner(db_session, plan.id, "first-worker")
    with pytest.raises(ValueError, match="lease expired"):
        ex._stop(db_session, plan, "stale_worker_error", "first-worker")
    assert db_session.get(Plan, plan.id).execution_json.get("stop_reason") is None
    assert db_session.query(ToolRun).count() == 0


@pytest.mark.parametrize("prior_status", ["pending", "running"])
def test_pending_old_worker_cannot_dispatch_after_fence(db_session, prior_status):
    _, plan, _ = prepared(db_session, attempts=2)
    step = plan.steps[0]
    run = ToolRun(tool_name=step.execution_json["tool"], status=prior_status, input_json=step.execution_json["inputs"])
    db_session.add(run)
    db_session.flush()
    step.execution_json = {**step.execution_json, "runs": [run.id]}
    db_session.commit()
    assert ex.resume(db_session, plan.id)["status"] == "completed"
    from app.services import tool_registry
    with pytest.raises(ValueError, match="pending execution"):
        tool_registry.run_tool(db_session, run.tool_name, run.input_json, prepared_run_id=run.id)
    expected = "cancelled_before_dispatch" if prior_status == "pending" else "interrupted_unknown"
    assert db_session.get(ToolRun, run.id).status == expected


def test_additive_migration_is_idempotent_and_preserves_existing_data(tmp_path, monkeypatch):
    import app.db as database
    engine = create_engine("sqlite:///" + (tmp_path / "old.sqlite3").as_posix())
    with engine.begin() as conn:
        for table in ("plans", "plan_steps", "tool_runs", "skill_patterns", "orchestration_runs"):
            conn.exec_driver_sql(f"CREATE TABLE {table} (id TEXT PRIMARY KEY, old_value TEXT)")
            conn.exec_driver_sql(f"INSERT INTO {table} VALUES ('synthetic-id', 'preserved')")
    monkeypatch.setattr(database, "engine", engine)
    database._ensure_skill_execution_columns()
    database._ensure_skill_execution_columns()
    with engine.connect() as conn:
        for table in ("plans", "plan_steps", "tool_runs", "skill_patterns", "orchestration_runs"):
            assert conn.exec_driver_sql(f"SELECT old_value FROM {table}").scalar() == "preserved"
    engine.dispose()


def test_concurrent_claim_and_idempotency_use_real_sql_reservations(db_session):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app import schemas
    from tests.test_skill_execution import configured

    skill = configured(db_session)
    skill_id = skill.id
    engine = db_session.get_bind()
    request = schemas.SkillRunRequest(idempotency_key="synthetic-concurrent-request", parameters={"text": "value"})
    barrier = Barrier(2)

    def create(_):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            return ex.create_run(db, skill_id, request).id

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(create, range(2)))
    assert ids[0] == ids[1] and db_session.query(Plan).count() == 1
    barrier = Barrier(2)

    def claim(i):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            try:
                ex._claim(db, ids[0], f"worker-{i}")
                return True
            except ValueError:
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(claim, range(2)))
    assert outcomes.count(True) == outcomes.count(False) == 1


def test_process_owner_identity_is_read_only_and_distinguishes_live_reused_and_unknown(monkeypatch):
    import app.services.skill_execution as skills

    identity = skills._owner_identity()
    assert not skills._dead_owner(identity)
    assert not skills._dead_owner(None) and not skills._dead_owner("invalid")
    value = json.loads(identity)
    value["birth"] = "synthetic previous process birth"
    assert skills._dead_owner(json.dumps(value))  # PID reuse must not revive old owner
    monkeypatch.setattr(skills, "_process_birth", lambda _pid: None)
    assert not skills._dead_owner(identity)  # access denied/unknown never permits reclaim


def test_unknown_current_process_identity_prevents_claim(db_session, monkeypatch):
    import app.services.skill_execution as skills
    _, plan, _ = prepared(db_session)
    monkeypatch.setattr(skills, "_process_birth", lambda _pid: None)
    with pytest.raises(ValueError, match="identity unavailable"):
        ex.resume(db_session, plan.id)
    assert db_session.query(ToolRun).count() == 0
