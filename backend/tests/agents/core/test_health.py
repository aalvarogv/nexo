from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.health import check_agent_health
from app.agents.models import AgentRun
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _now() -> datetime:
    return datetime(2026, 12, 10, 12, 0, tzinfo=MADRID)


def _succeeded_schedule_run(agent_id, finished_at: datetime) -> AgentRun:
    return AgentRun(
        agent_id=agent_id,
        trigger="schedule",
        status="succeeded",
        finished_at=finished_at,
    )


def test_health_is_none_without_a_schedule(db: Session) -> None:
    agent = create_test_agent(db, schedule=None)

    assert check_agent_health(db, agent, _now()) is None


def test_health_is_stalled_when_never_run(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True
    assert health.last_success_at is None


def test_health_is_not_stalled_shortly_after_a_successful_run(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    run = _succeeded_schedule_run(agent.id, _now() - timedelta(hours=2))
    db.add(run)
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False
    assert health.last_success_at == run.finished_at


def test_health_is_stalled_past_the_default_quiet_window(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    run = _succeeded_schedule_run(agent.id, _now() - timedelta(hours=28))
    db.add(run)
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True


def test_health_respects_a_custom_max_quiet_hours(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": "09:00"}, config={"max_quiet_hours": 3}
    )
    run = _succeeded_schedule_run(agent.id, _now() - timedelta(hours=4))
    db.add(run)
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True


def test_health_ignores_manual_runs(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="succeeded",
            finished_at=_now() - timedelta(minutes=5),
        )
    )
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True
    assert health.last_success_at is None
