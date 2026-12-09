"""Whether a scheduled agent has gone quiet (architecture.md §7, "Which
agents have gone quiet?"). Shared by Centinela's own report and the stats
page, so both agree on what "stalled" means — computed live from
`agent_run`, never read back from Centinela's own stored output.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.models import Agent, AgentRun

DEFAULT_MAX_QUIET_HOURS = 27  # one scheduled day (24h) plus a grace window


@dataclass
class AgentHealth:
    agent: Agent
    last_success_at: datetime | None
    stalled: bool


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
    """`None` when `agent` has no schedule — there's nothing to expect."""
    if agent.schedule is None:
        return None

    last_run = last_successful_schedule_run(session, agent)
    last_success_at = last_run.finished_at if last_run else None

    if last_success_at is None:
        stalled = True
    else:
        max_quiet_hours = agent.config.get("max_quiet_hours", DEFAULT_MAX_QUIET_HOURS)
        stalled = now - last_success_at >= timedelta(hours=max_quiet_hours)

    return AgentHealth(agent=agent, last_success_at=last_success_at, stalled=stalled)
