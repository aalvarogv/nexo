from datetime import timedelta

from sqlmodel import Session

from app.agents.core.staleness import is_stale
from app.agents.models import Agent, AgentRun
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


def _succeeded_run(agent: Agent, finished_at: object) -> AgentRun:
    return AgentRun(
        agent_id=agent.id,
        trigger="manual",
        status="succeeded",
        finished_at=finished_at,  # type: ignore[arg-type]
    )


def test_is_stale_true_when_no_successful_run(db: Session) -> None:
    agent = create_test_agent(db)
    assert is_stale(agent, None, get_datetime_utc()) is True


def test_is_stale_true_past_threshold(db: Session) -> None:
    agent = create_test_agent(db, config={"stale_after_minutes": 60})
    now = get_datetime_utc()
    run = _succeeded_run(agent, now - timedelta(minutes=61))
    assert is_stale(agent, run, now) is True


def test_is_stale_false_within_threshold(db: Session) -> None:
    agent = create_test_agent(db, config={"stale_after_minutes": 60})
    now = get_datetime_utc()
    run = _succeeded_run(agent, now - timedelta(minutes=10))
    assert is_stale(agent, run, now) is False


def test_is_stale_uses_default_when_unconfigured(db: Session) -> None:
    agent = create_test_agent(db, config={})
    now = get_datetime_utc()
    run = _succeeded_run(agent, now - timedelta(minutes=61))
    assert is_stale(agent, run, now) is True
