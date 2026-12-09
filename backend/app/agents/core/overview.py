"""Computes the Agents overview page's per-agent fields (architecture.md
§10): status and current step are already on `Agent`, everything else is
derived from `AgentRun`/`AgentRunStep` on read, never stored.
"""

from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.core.scheduler import next_scheduled_at
from app.agents.models import Agent, AgentOverviewPublic, AgentRun, AgentRunStep
from app.models import get_datetime_utc


def _current_step(session: Session, agent: Agent) -> str | None:
    if agent.status != "running":
        return None

    running_run = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id, AgentRun.status == "running")
        .order_by(col(AgentRun.started_at).desc())
        .limit(1)
    ).first()
    if running_run is None:
        return None

    step = session.exec(
        select(AgentRunStep)
        .where(AgentRunStep.run_id == running_run.id, AgentRunStep.status == "running")
        .order_by(col(AgentRunStep.started_at).desc())
        .limit(1)
    ).first()
    return step.name if step else None


def _success_rate_7d(session: Session, agent: Agent, now: datetime) -> float | None:
    window_start = now - timedelta(days=7)
    runs = session.exec(
        select(AgentRun).where(
            AgentRun.agent_id == agent.id,
            col(AgentRun.finished_at).is_not(None),
            col(AgentRun.finished_at) >= window_start,
            col(AgentRun.status).in_(["succeeded", "failed"]),
        )
    ).all()
    if not runs:
        return None
    succeeded = sum(1 for run in runs if run.status == "succeeded")
    return succeeded / len(runs)


def build_overview(
    session: Session, agent: Agent, now: datetime | None = None
) -> AgentOverviewPublic:
    now = now or get_datetime_utc()

    last_run = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id)
        .order_by(col(AgentRun.started_at).desc())
        .limit(1)
    ).first()

    last_successful_schedule_run = session.exec(
        select(AgentRun)
        .where(
            AgentRun.agent_id == agent.id,
            AgentRun.trigger == "schedule",
            AgentRun.status == "succeeded",
        )
        .order_by(col(AgentRun.finished_at).desc())
        .limit(1)
    ).first()

    return AgentOverviewPublic(
        **agent.model_dump(),
        current_step=_current_step(session, agent),
        last_run_at=last_run.started_at if last_run else None,
        last_run_status=last_run.status if last_run else None,
        next_run_at=next_scheduled_at(agent, now, last_successful_schedule_run),
        success_rate_7d=_success_rate_7d(session, agent, now),
    )
