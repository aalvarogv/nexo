from dataclasses import dataclass
from datetime import datetime, time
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


def _schedule(agent: Agent) -> dict[str, Any]:
    return {**DEFAULT_SCHEDULE, **(agent.schedule or {})}


def is_due(
    agent: Agent, now: datetime, last_successful_schedule_run: AgentRun | None
) -> bool:
    """Whether a `schedule` trigger should actually run `agent` right now.

    Due once local time reaches `daily_at` and no successful `schedule` run
    has finished yet today (local date). GitHub Actions doesn't guarantee
    exact timing for scheduled workflows, so a late or delayed caller simply
    runs as soon as it arrives instead of missing the whole day — see ADR
    0003.
    """
    schedule = _schedule(agent)
    tz = ZoneInfo(schedule["timezone"])
    local_now = now.astimezone(tz)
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
