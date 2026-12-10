import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.scheduler import is_due, next_scheduled_at
from app.agents.models import AgentRun
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _madrid(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=MADRID)


def _succeeded_run(finished_at: datetime) -> AgentRun:
    return AgentRun(
        agent_id=uuid.uuid4(),  # not persisted; is_due only reads finished_at
        trigger="schedule",
        status="succeeded",
        finished_at=finished_at,
    )


def test_is_due_false_before_daily_at(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 8, 0)

    assert is_due(agent, now, None) is False


def test_is_due_true_after_daily_at_with_no_prior_run(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 9, 30)

    assert is_due(agent, now, None) is True


def test_is_due_false_when_already_ran_today(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    assert is_due(agent, now, last_run) is False


def test_is_due_true_when_last_run_was_yesterday(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 9, 9, 5))

    assert is_due(agent, now, last_run) is True


def test_next_scheduled_at_is_none_without_a_schedule(db: Session) -> None:
    agent = create_test_agent(db, schedule=None)
    now = _madrid(2026, 12, 10, 9, 30)

    assert next_scheduled_at(agent, now, None) is None


def test_next_scheduled_at_is_later_today_before_daily_at(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 8, 0)

    next_run = next_scheduled_at(agent, now, None)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 10, 9, 0)


def test_next_scheduled_at_is_now_when_overdue(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 9, 30)

    assert next_scheduled_at(agent, now, None) == now


def test_next_scheduled_at_is_tomorrow_once_already_run_today(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    next_run = next_scheduled_at(agent, now, last_run)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 11, 9, 0)


# `day_of_week` cases (ADR 0006). 2026-12-10 is a Thursday ("thu"),
# 2026-12-13 is the following Sunday ("sun").


def test_is_due_false_on_wrong_weekday(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00", "day_of_week": "sun"})
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday

    assert is_due(agent, now, None) is False


def test_is_due_true_on_matching_weekday(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00", "day_of_week": "thu"})
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday

    assert is_due(agent, now, None) is True


def test_next_scheduled_at_skips_forward_to_matching_weekday(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00", "day_of_week": "sun"})
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday, already past daily_at

    next_run = next_scheduled_at(agent, now, None)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 13, 9, 0)  # Sunday
