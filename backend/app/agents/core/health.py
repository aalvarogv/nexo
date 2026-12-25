"""Whether a scheduled agent has gone quiet (architecture.md §7, "Which
agents have gone quiet?"). Shared by Centinela's own report and the stats
page, so both agree on what "stalled" means — computed live from
`agent_run`, never read back from Centinela's own stored output.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.core.scheduler import most_recent_due_at
from app.agents.models import Agent, AgentRun

# How long past a missed occurrence to wait before calling it stalled —
# absorbs ordinary lateness (a slow GitHub Actions runner, a backend
# that was asleep on Render's free tier) without false-flagging it.
DEFAULT_STALL_GRACE_MINUTES = 60


@dataclass
class AgentHealth:
    agent: Agent
    last_success_at: datetime | None
    stalled: bool
    # When `agent` was last due, or `None` if there's nothing to expect
    # (no schedule, or `stalled` is False because it isn't stalled at
    # all) — exposed so a caller can apply its own, longer threshold on
    # top of "stalled" for a specific purpose (Centinela's own
    # `notify_after_minutes`, see docs/agents/centinela.md) without
    # recomputing `most_recent_due_at` itself.
    due_at: datetime | None = None


def last_successful_schedule_run(session: Session, agent: Agent) -> AgentRun | None:
    return session.exec(
        select(AgentRun)
        .where(
            AgentRun.agent_id == agent.id,
            AgentRun.trigger == "schedule",
            AgentRun.status == "succeeded",
        )
        .order_by(col(AgentRun.finished_at).desc())
        .limit(1)
    ).first()


def check_agent_health(
    session: Session, agent: Agent, now: datetime
) -> AgentHealth | None:
    """`None` when `agent` has no schedule — there's nothing to expect.

    Stalled means `agent` was due — per its own schedule, daily or
    weekly, via `most_recent_due_at` — and hasn't had a successful
    `schedule`-triggered run since, for longer than its grace period.
    This is schedule-relative, not a rolling quiet window: a weekly
    agent isn't "stalled" every day it doesn't run, and a brand-new
    agent isn't stalled over an occurrence that predates it (bounded by
    `created_at` inside `most_recent_due_at`). A paused agent is never
    stalled — pausing is deliberate, not something to flag or retrigger.
    """
    if agent.schedule is None:
        return None

    last_run = last_successful_schedule_run(session, agent)
    last_success_at = last_run.finished_at if last_run else None

    if agent.status == "paused":
        return AgentHealth(agent=agent, last_success_at=last_success_at, stalled=False)

    due_at = most_recent_due_at(agent, now)
    if due_at is None:
        return AgentHealth(agent=agent, last_success_at=last_success_at, stalled=False)

    succeeded_since_due = last_success_at is not None and last_success_at >= due_at
    grace = timedelta(
        minutes=agent.config.get("stall_grace_minutes", DEFAULT_STALL_GRACE_MINUTES)
    )
    stalled = not succeeded_since_due and now - due_at >= grace

    return AgentHealth(
        agent=agent, last_success_at=last_success_at, stalled=stalled, due_at=due_at
    )
