from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import Session, col, select

from app.agents.core.runner import (
    AgentAlreadyRunningError,
    AgentCooldownError,
    AgentNotRegisteredError,
    AgentPausedError,
    run_agent,
)
from app.agents.models import Agent, AgentRun
from app.models import get_datetime_utc

DEFAULT_SCHEDULE: dict[str, Any] = {
    "daily_at": "09:00",
    "timezone": "Europe/Madrid",
    "cooldown_minutes": 30,
}

# Index 0 = Monday, matching `datetime.weekday()`, so `WEEKDAY_CODES[n]`
# reads straight off `local_now.weekday()` with no offset arithmetic.
WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _schedule(agent: Agent) -> dict[str, Any]:
    return {**DEFAULT_SCHEDULE, **(agent.schedule or {})}


def _matches_day(schedule: dict[str, Any], local_now: datetime) -> bool:
    """True for a daily schedule (no `day_of_week` key) or when `local_now`
    falls on the configured weekday.

    `day_of_week` is additive, not a schema change — see
    `docs/decisions/0006-generalised-agent-scheduling.md`: an existing daily
    agent's `schedule` simply never sets it, so this reads the same as
    before for Meteo and Centinela.
    """
    day_of_week = schedule.get("day_of_week")
    if day_of_week is None:
        return True
    return bool(WEEKDAY_CODES[local_now.weekday()] == day_of_week)


def is_due(
    agent: Agent, now: datetime, last_successful_schedule_run: AgentRun | None
) -> bool:
    """Whether a `schedule` trigger should actually run `agent` right now.

    Due once local time reaches `daily_at`, the day matches (if the
    schedule names a `day_of_week`), and no successful `schedule` run has
    finished yet today (local date). GitHub Actions doesn't guarantee exact
    timing for scheduled workflows, so a late or delayed caller simply runs
    as soon as it arrives instead of missing the whole day — see ADR 0003
    and ADR 0006.
    """
    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    local_now = now.astimezone(tz)

    if not _matches_day(schedule, local_now):
        return False

    hour, minute = (int(part) for part in schedule["daily_at"].split(":"))
    if local_now.time() < time(hour, minute):
        return False

    if (
        last_successful_schedule_run is not None
        and last_successful_schedule_run.finished_at is not None
        and last_successful_schedule_run.finished_at.astimezone(tz).date()
        == local_now.date()
    ):
        return False

    return True


def next_scheduled_at(
    agent: Agent, now: datetime, last_successful_schedule_run: AgentRun | None
) -> datetime | None:
    """When `agent`'s schedule trigger will next fire, for display only.

    `None` means the agent has no schedule configured at all (manual/event
    only) — not that it's overdue. An overdue agent (due now but not run
    yet today, e.g. the scheduler hasn't caught up) reports *now* rather
    than a time in the past.
    """
    if agent.schedule is None:
        return None

    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    hour, minute = (int(part) for part in schedule["daily_at"].split(":"))
    local_now = now.astimezone(tz)

    if is_due(agent, now, last_successful_schedule_run):
        return now

    next_local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if next_local <= local_now:
        next_local += timedelta(days=1)

    day_of_week = schedule.get("day_of_week")
    if day_of_week is not None:
        while WEEKDAY_CODES[next_local.weekday()] != day_of_week:
            next_local += timedelta(days=1)

    return next_local.astimezone(UTC)


def most_recent_due_at(agent: Agent, now: datetime) -> datetime | None:
    """The most recent scheduled moment at or before `now`, or `None` if
    `agent` has no schedule or hasn't reached one yet since it was
    created (a `day_of_week` schedule whose matching day hasn't come
    round, or a daily schedule created after today's `daily_at`).

    Mirrors `is_due`/`next_scheduled_at`'s day/time matching but looks
    backward: this is "was the agent due, and since when" (Centinela's
    stalled check, `app.agents.core.health`), as opposed to "should the
    scheduler run it right now" (`is_due`). The `created_at` bound is
    what stops a freshly added agent from reading as stalled over an
    occurrence that happened before it existed.
    """
    if agent.schedule is None:
        return None

    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    local_now = now.astimezone(tz)
    hour, minute = (int(part) for part in schedule["daily_at"].split(":"))

    candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate > local_now:
        candidate -= timedelta(days=1)

    day_of_week = schedule.get("day_of_week")
    if day_of_week is not None:
        for _ in range(7):
            if WEEKDAY_CODES[candidate.weekday()] == day_of_week:
                break
            candidate -= timedelta(days=1)

    due_at = candidate.astimezone(UTC)
    if due_at < agent.created_at:
        return None
    return due_at


@dataclass
class ScheduleCheckResult:
    ran: bool
    run: AgentRun | None = None
    reason: str | None = None


def trigger_scheduled_run(
    session: Session, agent: Agent, now: datetime | None = None
) -> ScheduleCheckResult:
    """Runs `agent` with trigger="schedule" if, and only if, it is due.

    Shared by the GitHub-Actions-facing endpoint and the local in-process
    scheduler, so "is it due" and the run itself are checked the same way
    regardless of what triggered the check.
    """
    now = now or get_datetime_utc()

    last_successful = session.exec(
        select(AgentRun)
        .where(
            AgentRun.agent_id == agent.id,
            AgentRun.trigger == "schedule",
            AgentRun.status == "succeeded",
        )
        .order_by(col(AgentRun.finished_at).desc())
        .limit(1)
    ).first()

    if not is_due(agent, now, last_successful):
        return ScheduleCheckResult(ran=False, reason="not due")

    try:
        run = run_agent(session, agent, trigger="schedule", now=now)
    except (AgentPausedError, AgentAlreadyRunningError, AgentCooldownError) as error:
        return ScheduleCheckResult(ran=False, reason=str(error))
    except AgentNotRegisteredError:
        raise

    return ScheduleCheckResult(ran=True, run=run)
