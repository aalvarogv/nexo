import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.core.scheduler import (
    ScheduleAttempts,
    is_due,
    next_scheduled_at,
    trigger_scheduled_run,
)
from app.agents.models import Agent, AgentRun
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _madrid(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=MADRID)


# Well before every `now` used below — see tests/agents/core/test_health.py's
# own `LONG_AGO`: `is_due` (like `most_recent_due_at`) never reads as due
# over an occurrence that predates the agent's own creation.
LONG_AGO = _madrid(2026, 1, 1, 0, 0)


def _succeeded_run(finished_at: datetime) -> AgentRun:
    return AgentRun(
        agent_id=uuid.uuid4(),  # not persisted; is_due only reads finished_at
        trigger="schedule",
        status="succeeded",
        finished_at=finished_at,
    )


def _failed_run(
    finished_at: datetime, *, retry_after_seconds: float | None = None
) -> AgentRun:
    return AgentRun(
        agent_id=uuid.uuid4(),
        trigger="schedule",
        status="failed",
        finished_at=finished_at,
        retryable=True,
        retry_after_seconds=retry_after_seconds,
    )


def test_is_due_false_before_daily_at(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 8, 0)

    assert is_due(agent, now, None) is False


def test_is_due_true_after_daily_at_with_no_prior_run(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)

    assert is_due(agent, now, None) is True


def test_is_due_false_when_already_ran_today(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    assert is_due(agent, now, last_run) is False


def test_is_due_true_when_last_run_was_yesterday(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 9, 9, 5))

    assert is_due(agent, now, last_run) is True


def test_next_scheduled_at_is_none_without_a_schedule(db: Session) -> None:
    agent = create_test_agent(db, schedule=None, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)

    assert next_scheduled_at(agent, now, None) is None


def test_next_scheduled_at_is_later_today_before_daily_at(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 8, 0)

    next_run = next_scheduled_at(agent, now, None)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 10, 9, 0)


def test_next_scheduled_at_is_now_when_overdue(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)

    assert next_scheduled_at(agent, now, None) == now


def test_next_scheduled_at_is_tomorrow_once_already_run_today(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    next_run = next_scheduled_at(agent, now, last_run)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 11, 9, 0)


# `day_of_week` cases (ADR 0006). 2026-12-10 is a Thursday ("thu"),
# 2026-12-13 is the following Sunday ("sun").


def test_is_due_false_on_wrong_weekday(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": "09:00", "day_of_week": "sun"}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday

    assert is_due(agent, now, None) is False


def test_is_due_true_on_matching_weekday(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": "09:00", "day_of_week": "thu"}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday

    assert is_due(agent, now, None) is True


def test_next_scheduled_at_skips_forward_to_matching_weekday(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": "09:00", "day_of_week": "sun"}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 9, 30)  # Thursday, already past daily_at

    next_run = next_scheduled_at(agent, now, None)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 13, 9, 0)  # Sunday


# Several daily times (Meteo's two-slot schedule: 09:00 and 17:00).


def test_is_due_true_at_the_second_daily_slot_after_the_first_already_ran(
    db: Session,
) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": ["09:00", "17:00"]}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 17, 5)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))  # this morning's slot

    assert is_due(agent, now, last_run) is True


def test_is_due_false_at_the_second_daily_slot_once_it_already_ran(
    db: Session,
) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": ["09:00", "17:00"]}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 17, 30)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 17, 5))

    assert is_due(agent, now, last_run) is False


def test_is_due_false_between_the_two_daily_slots(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": ["09:00", "17:00"]}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 12, 0)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    assert is_due(agent, now, last_run) is False


def test_next_scheduled_at_is_the_afternoon_slot_between_the_two(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": ["09:00", "17:00"]}, created_at=LONG_AGO
    )
    now = _madrid(2026, 12, 10, 12, 0)
    last_run = _succeeded_run(_madrid(2026, 12, 10, 9, 5))

    next_run = next_scheduled_at(agent, now, last_run)

    assert next_run is not None
    assert next_run.astimezone(MADRID) == _madrid(2026, 12, 10, 17, 0)


# Scheduled retry (`retry_minutes`) — Meteo's 429/timeout/network handling,
# see docs/agents/meteo.md "Limits and failure handling".


def test_is_due_false_right_after_a_failure_before_the_retry_delay(db: Session) -> None:
    agent = create_test_agent(
        db,
        schedule={"daily_at": "09:00", "retry_minutes": 45},
        created_at=LONG_AGO,
    )
    now = _madrid(2026, 12, 10, 9, 20)  # 20 min after the 09:00 failure
    failed = _failed_run(_madrid(2026, 12, 10, 9, 0))

    assert (
        is_due(
            agent,
            now,
            None,
            attempts_since_due=ScheduleAttempts(count=1, latest=failed),
        )
        is False
    )


def test_is_due_true_once_the_retry_delay_has_passed(db: Session) -> None:
    agent = create_test_agent(
        db,
        schedule={"daily_at": "09:00", "retry_minutes": 45},
        created_at=LONG_AGO,
    )
    now = _madrid(2026, 12, 10, 9, 46)
    failed = _failed_run(_madrid(2026, 12, 10, 9, 0))

    assert (
        is_due(
            agent,
            now,
            None,
            attempts_since_due=ScheduleAttempts(count=1, latest=failed),
        )
        is True
    )


def test_is_due_respects_a_shorter_retry_after_header(db: Session) -> None:
    agent = create_test_agent(
        db,
        schedule={"daily_at": "09:00", "retry_minutes": 45},
        created_at=LONG_AGO,
    )
    now = _madrid(2026, 12, 10, 9, 6)  # 6 min after, well under 45
    failed = _failed_run(_madrid(2026, 12, 10, 9, 0), retry_after_seconds=300)  # 5 min

    assert (
        is_due(
            agent,
            now,
            None,
            attempts_since_due=ScheduleAttempts(count=1, latest=failed),
        )
        is True
    )


def test_is_due_false_once_the_retry_itself_has_also_failed(db: Session) -> None:
    # Original attempt + one retry already happened this slot — no
    # second retry, wait for the next regular slot.
    agent = create_test_agent(
        db,
        schedule={"daily_at": "09:00", "retry_minutes": 45},
        created_at=LONG_AGO,
    )
    now = _madrid(2026, 12, 10, 11, 0)
    retry_failed = _failed_run(_madrid(2026, 12, 10, 9, 45))

    assert (
        is_due(
            agent,
            now,
            None,
            attempts_since_due=ScheduleAttempts(count=2, latest=retry_failed),
        )
        is False
    )


def test_is_due_true_without_retry_minutes_even_after_a_failure(db: Session) -> None:
    # No `retry_minutes` configured (every other agent today): a failed
    # scheduled run keeps reading as due on every poll, unchanged from
    # before this feature existed.
    agent = create_test_agent(db, schedule={"daily_at": "09:00"}, created_at=LONG_AGO)
    now = _madrid(2026, 12, 10, 9, 5)
    failed = _failed_run(_madrid(2026, 12, 10, 9, 0))

    assert (
        is_due(
            agent,
            now,
            None,
            attempts_since_due=ScheduleAttempts(count=1, latest=failed),
        )
        is True
    )


def test_trigger_scheduled_run_retries_a_failed_fetch_once(db: Session) -> None:
    # `run_agent` always timestamps a run with the real clock, regardless
    # of the simulated `now` passed in for scheduling decisions (see
    # test_runner.py's own cooldown tests) — so the original failure this
    # retry responds to is inserted directly, the same way, rather than
    # produced by actually running the (here irrelevant) handler.
    agent = create_test_agent(
        db,
        mode="live",
        autonomy={"do_it": 0},
        schedule={"daily_at": "09:00", "retry_minutes": 45},
        created_at=LONG_AGO,
    )

    def _handler(
        step_logger: StepLogger, _agent: Agent, _run: AgentRun
    ) -> AgentRunResult:
        gate = propose_action(step_logger.session, _agent, _run, "do_it", "do it")
        gate.execute(lambda: None)
        return AgentRunResult(summary="ok", output=None)

    register_agent(agent.slug)(_handler)

    original_failure = AgentRun(
        agent_id=agent.id,
        trigger="schedule",
        status="failed",
        started_at=_madrid(2026, 12, 10, 9, 0).astimezone(UTC),
        finished_at=_madrid(2026, 12, 10, 9, 0).astimezone(UTC),
        retryable=True,
    )
    db.add(original_failure)
    db.commit()

    too_soon = trigger_scheduled_run(db, agent, now=_madrid(2026, 12, 10, 9, 20))
    assert too_soon.ran is False

    retried = trigger_scheduled_run(db, agent, now=_madrid(2026, 12, 10, 9, 50))
    assert retried.ran is True
    assert retried.run is not None
    assert retried.run.status == "succeeded"

    no_more_runs = trigger_scheduled_run(db, agent, now=_madrid(2026, 12, 10, 10, 30))
    assert no_more_runs.ran is False
