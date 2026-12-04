from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.models import Agent, AgentRun

DEFAULT_STALE_AFTER_MINUTES = 60


def latest_successful_run(session: Session, agent: Agent) -> AgentRun | None:
    return session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id, AgentRun.status == "succeeded")
        .order_by(col(AgentRun.finished_at).desc())
        .limit(1)
    ).first()


def is_stale(agent: Agent, run: AgentRun | None, now: datetime) -> bool:
    """Whether `run` (the agent's latest successful run) is too old to serve as-is.

    No successful run at all counts as stale, so a freshly seeded agent
    (new database, first deploy) is treated the same way as an outdated one.
    """
    if run is None or run.finished_at is None:
        return True
    stale_after_minutes = agent.config.get(
        "stale_after_minutes", DEFAULT_STALE_AFTER_MINUTES
    )
    return now - run.finished_at >= timedelta(minutes=stale_after_minutes)
