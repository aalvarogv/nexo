from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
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
# reads straight off a date's `.weekday()` with no offset arithmetic.
WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# How far back/forward the due-slot search looks for a matching
# `day_of_week` before giving up — one more than 7 so "today" plus every
# other day of the week is covered.
MAX_DAY_SEARCH = 8


def _schedule(agent: Agent) -> dict[str, Any]:
    return {**DEFAULT_SCHEDULE, **(agent.schedule or {})}


def _daily_times(schedule: dict[str, Any]) -> list[time]:
    """`daily_at` as a sorted list of times, whether the schedule names
    one ("09:00") or several (["09:00", "17:00"]) — see
    docs/decisions/0006-generalised-agent-scheduling.md: additive, not a
    schema change, so a single-time agent's schedule reads the same as
    before.
    """
    raw = schedule["daily_at"]
    values = raw if isinstance(raw, list) else [raw]
    result = []
    for value in values:
        hour_str, minute_str = value.split(":")
        result.append(time(int(hour_str), int(minute_str)))
    return sorted(result)


def _day_matches(schedule: dict[str, Any], day: date) -> bool:
    day_of_week = schedule.get("day_of_week")
    return day_of_week is None or WEEKDAY_CODES[day.weekday()] == day_of_week


def _most_recent_due_slot(schedule: dict[str, Any], local_now: datetime) -> datetime:
    """The latest configured `daily_at` time, on the latest day matching
    `day_of_week` (if any), at or before `local_now`. Always finds one —
    it looks back as many days as it takes — `most_recent_due_at` bounds
    this against the agent's own `created_at` separately. `is_due` uses
    its own same-day-only variant instead (below) — it never catches up
    on an occurrence from a previous day at all, so it has no need for
    that bound.
    """
    times = _daily_times(schedule)
    candidate_date = local_now.date()
    for _ in range(MAX_DAY_SEARCH):
        if _day_matches(schedule, candidate_date):
            for slot_time in reversed(times):
                candidate = datetime.combine(
                    candidate_date, slot_time, tzinfo=local_now.tzinfo
                )
                if candidate <= local_now:
                    return candidate
        candidate_date -= timedelta(days=1)
    raise AssertionError("unreachable: every schedule has at least one daily_at time")


def _next_due_slot(schedule: dict[str, Any], local_now: datetime) -> datetime:
    """The earliest configured `daily_at` time, on the earliest matching
    day, strictly after `local_now` — the forward-looking counterpart to
    `_most_recent_due_slot`, for display only (`next_scheduled_at`).
    """
    times = _daily_times(schedule)
    candidate_date = local_now.date()
    for _ in range(MAX_DAY_SEARCH):
        if _day_matches(schedule, candidate_date):
            for slot_time in times:
                candidate = datetime.combine(
                    candidate_date, slot_time, tzinfo=local_now.tzinfo
                )
                if candidate > local_now:
                    return candidate
        candidate_date += timedelta(days=1)
    raise AssertionError("unreachable: every schedule has at least one daily_at time")


@dataclass
class ScheduleAttempts:
    """Schedule-triggered runs since the current due slot opened — lets
    `is_due` cap a schedule's own retry (`retry_minutes`) at one attempt,
    without every agent's schedule needing to know retries exist at all.
    Built by `trigger_scheduled_run`, which has the database session;
    `is_due` itself stays a pure function.
    """

    count: int
    latest: AgentRun | None


def is_due(
    agent: Agent,
    now: datetime,
    last_successful_schedule_run: AgentRun | None,
    *,
    attempts_since_due: ScheduleAttempts | None = None,
) -> bool:
    """Whether a `schedule` trigger should actually run `agent` right now.

    Due once local time reaches any of the schedule's `daily_at` times,
    the day matches (if the schedule names a `day_of_week`), and no
    successful `schedule` run has finished since that due slot opened.
    GitHub Actions doesn't guarantee exact timing for scheduled workflows,
    so a late or delayed caller simply runs as soon as it arrives instead
    of missing the whole day — see ADR 0003 and ADR 0006.

    `attempts_since_due`, when the schedule sets `retry_minutes` (see
    docs/agents/meteo.md), additionally allows exactly one retry after a
    failed attempt, no sooner than `retry_minutes` later (or the failed
    run's own `retry_after_seconds`, if it carried one) — then nothing
    further until the next due slot. Agents that don't set `retry_minutes`
    keep the plain due-slot behaviour regardless of what's passed here.
    """
    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    local_now = now.astimezone(tz)

    # Same-day only — unlike `most_recent_due_at` (staleness, which does
    # look back across days), a day that's wholly missed is never caught
    # up on a later day: it just waits for its next occurrence. See ADR
    # 0003/0006 — "due" only ever means "today's (or this matching day's)
    # own slot, reached late", not an arbitrarily old backlog.
    if not _day_matches(schedule, local_now.date()):
        return False

    times = _daily_times(schedule)
    elapsed_today = [t for t in times if t <= local_now.time()]
    if not elapsed_today:
        return False

    due_slot = datetime.combine(local_now.date(), elapsed_today[-1], tzinfo=tz)

    if (
        last_successful_schedule_run is not None
        and last_successful_schedule_run.finished_at is not None
        and last_successful_schedule_run.finished_at >= due_slot
    ):
        return False

    retry_minutes = schedule.get("retry_minutes")
    if (
        retry_minutes is None
        or attempts_since_due is None
        or attempts_since_due.count == 0
    ):
        return True

    # Already attempted this slot at least once. Without the retry
    # feature this would still read as due on every poll (the plain
    # "no success since due_slot" check above already covers that for
    # every other agent) — `retry_minutes` narrows it to one retry.
    if attempts_since_due.count >= 2:
        return False  # original attempt + one retry already happened

    latest = attempts_since_due.latest
    if latest is None or latest.status != "failed" or latest.finished_at is None:
        return True  # defensive: shouldn't happen when count >= 1

    delay = (
        timedelta(seconds=latest.retry_after_seconds)
        if latest.retry_after_seconds is not None
        else timedelta(minutes=retry_minutes)
    )
    return now >= latest.finished_at + delay


def next_scheduled_at(
    agent: Agent, now: datetime, last_successful_schedule_run: AgentRun | None
) -> datetime | None:
    """When `agent`'s schedule trigger will next fire, for display only.

    `None` means the agent has no schedule configured at all (manual/event
    only) — not that it's overdue. An overdue agent (due now but not run
    yet today, e.g. the scheduler hasn't caught up) reports *now* rather
    than a time in the past. Doesn't account for a pending retry
    (`retry_minutes`) — display-only, and the retry is at most
    `retry_minutes` sooner than the next regular slot anyway.
    """
    if agent.schedule is None:
        return None

    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    local_now = now.astimezone(tz)

    if is_due(agent, now, last_successful_schedule_run):
        return now

    return _next_due_slot(schedule, local_now).astimezone(UTC)


def most_recent_due_at(agent: Agent, now: datetime) -> datetime | None:
    """The most recent scheduled moment at or before `now`, or `None` if
    `agent` has no schedule or hasn't reached one yet since it was
    created (a `day_of_week` schedule whose matching day hasn't come
    round, or a daily schedule created after today's last `daily_at`).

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

    due_at = _most_recent_due_slot(schedule, local_now).astimezone(UTC)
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

    attempts_since_due = None
    schedule = _schedule(agent)
    if schedule.get("retry_minutes") is not None:
        due_at = most_recent_due_at(agent, now)
        if due_at is not None:
            runs_since_due = session.exec(
                select(AgentRun)
                .where(
                    AgentRun.agent_id == agent.id,
                    AgentRun.trigger == "schedule",
                    col(AgentRun.started_at) >= due_at,
                )
                .order_by(col(AgentRun.started_at).desc())
            ).all()
            attempts_since_due = ScheduleAttempts(
                count=len(runs_since_due),
                latest=runs_since_due[0] if runs_since_due else None,
            )

    if not is_due(agent, now, last_successful, attempts_since_due=attempts_since_due):
        return ScheduleCheckResult(ran=False, reason="not due")

    try:
        run = run_agent(session, agent, trigger="schedule", now=now)
    except (AgentPausedError, AgentAlreadyRunningError, AgentCooldownError) as error:
        return ScheduleCheckResult(ran=False, reason=str(error))
    except AgentNotRegisteredError:
        raise

    return ScheduleCheckResult(ran=True, run=run)
