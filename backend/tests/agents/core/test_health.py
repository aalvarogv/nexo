from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.health import check_agent_health
from app.agents.models import AgentRun
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")

# A fixed Thursday, so a weekly `day_of_week="sun"` schedule's most recent
# occurrence (last Sunday) is a few days in the past, not "today".
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=MADRID)
LONG_AGO = NOW - timedelta(days=60)


def _now() -> datetime:
    return NOW


def _succeeded_schedule_run(agent_id, finished_at: datetime) -> AgentRun:
    return AgentRun(
        agent_id=agent_id,
        trigger="schedule",
        status="succeeded",
        finished_at=finished_at,
    )


def test_health_is_none_without_a_schedule(db: Session) -> None:
    agent = create_test_agent(db, schedule=None, created_at=LONG_AGO)

    assert check_agent_health(db, agent, _now()) is None


def test_health_is_not_due_yet_for_a_brand_new_agent(db: Session) -> None:
    # Created at `_now()` itself: today's 09:00 occurrence (already past
    # by the time we check) happened before the agent existed, so there's
    # no occurrence yet for it to have missed.
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=_now())

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False
    assert health.last_success_at is None


def test_health_is_not_stalled_within_the_grace_period(db: Session) -> None:
    # Due 30 minutes ago — inside the default 60-minute grace window.
    agent = create_test_agent(db, schedule={"daily_at": "11:30"}, created_at=LONG_AGO)

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False
    assert health.last_success_at is None


def test_health_is_stalled_past_due_when_never_run(db: Session) -> None:
    # Due 3 hours ago, well past the default grace window, never run.
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True
    assert health.last_success_at is None
    assert health.due_at == datetime(2026, 12, 10, 9, 0, tzinfo=MADRID)


def test_health_is_not_stalled_once_succeeded_since_the_due_occurrence(
    db: Session,
) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    run = _succeeded_schedule_run(agent.id, _now() - timedelta(hours=2))
    db.add(run)
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False
    assert health.last_success_at == run.finished_at


def test_health_respects_a_custom_grace_period(db: Session) -> None:
    # Due 30 minutes ago — inside the default grace window, but past a
    # custom, shorter one.
    agent = create_test_agent(
        db,
        schedule={"daily_at": "11:30"},
        created_at=LONG_AGO,
        config={"stall_grace_minutes": 10},
    )

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True


def test_health_ignores_manual_runs(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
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


def test_health_never_flags_a_paused_agent(db: Session) -> None:
    agent = create_test_agent(
        db, status="paused", schedule={"daily_at": "09:00"}, created_at=LONG_AGO
    )

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False


def test_health_weekly_agent_is_not_stalled_mid_week_after_last_sundays_run(
    db: Session,
) -> None:
    agent = create_test_agent(
        db,
        schedule={"daily_at": "20:00", "day_of_week": "sun"},
        created_at=LONG_AGO,
    )
    last_sunday = datetime(2026, 12, 6, 20, 30, tzinfo=MADRID)
    db.add(_succeeded_schedule_run(agent.id, last_sunday))
    db.commit()

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is False
    assert health.last_success_at == last_sunday


def test_health_weekly_agent_is_stalled_past_grace_when_never_run(
    db: Session,
) -> None:
    agent = create_test_agent(
        db,
        schedule={"daily_at": "20:00", "day_of_week": "sun"},
        created_at=LONG_AGO,
    )

    health = check_agent_health(db, agent, _now())

    assert health is not None
    assert health.stalled is True
