from datetime import timedelta

from pydantic import BaseModel
from sqlmodel import Session

from app.agents.core.llm import enqueue_llm_job
from app.agents.core.timeline import build_timeline
from app.agents.models import AgentRun
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _Schema(BaseModel):
    ok: bool


def test_a_run_with_no_llm_job_is_cloud(db: Session) -> None:
    agent = create_test_agent(db)
    now = get_datetime_utc()
    run = AgentRun(agent_id=agent.id, trigger="schedule", status="succeeded")
    db.add(run)
    db.commit()

    blocks = build_timeline(db, now)

    block = next(b for b in blocks if b.agent_id == agent.id)
    assert block.kind == "cloud"


def test_a_run_with_a_queued_llm_job_is_local_worker(db: Session) -> None:
    agent = create_test_agent(db)
    now = get_datetime_utc()
    run = AgentRun(agent_id=agent.id, trigger="schedule", status="succeeded")
    db.add(run)
    db.commit()
    db.refresh(run)
    enqueue_llm_job(db, agent, run, "prompt", _Schema)

    blocks = build_timeline(db, now)

    block = next(b for b in blocks if b.agent_id == agent.id)
    assert block.kind == "local_worker"


def test_a_failed_run_is_failed_regardless_of_llm_job(db: Session) -> None:
    agent = create_test_agent(db)
    now = get_datetime_utc()
    run = AgentRun(agent_id=agent.id, trigger="schedule", status="failed", error="boom")
    db.add(run)
    db.commit()

    blocks = build_timeline(db, now)

    block = next(b for b in blocks if b.agent_id == agent.id)
    assert block.kind == "failed"


def test_a_run_from_yesterday_is_excluded(db: Session) -> None:
    agent = create_test_agent(db)
    now = get_datetime_utc()
    run = AgentRun(agent_id=agent.id, trigger="schedule", status="succeeded")
    db.add(run)
    db.commit()
    run.started_at = now - timedelta(days=1)
    db.add(run)
    db.commit()

    blocks = build_timeline(db, now)

    assert all(b.agent_id != agent.id for b in blocks)


def test_a_paused_scheduled_agent_gets_no_planned_block(db: Session) -> None:
    agent = create_test_agent(
        db,
        status="paused",
        schedule={"daily_at": "09:00", "timezone": "UTC"},
    )
    now = get_datetime_utc().replace(hour=6, minute=0, second=0, microsecond=0)

    blocks = build_timeline(db, now)

    assert all(not (b.agent_id == agent.id and b.kind == "planned") for b in blocks)
