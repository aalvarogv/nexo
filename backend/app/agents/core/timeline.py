"""Today's cross-agent run timeline, for the Agents overview's "Today's
timeline" card (docs/design/ui-review-decisions.md, Agents section). Reads
`AgentRun`/`LlmJob`, never a new table — a run that is "cloud" vs. "your
PC" is distinguished by whether any `LlmJob` was queued for it, not by a
stored flag, since the backend itself never knows which machine executed
a given step until a local job shows up against it.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlmodel import Session, col, select

from app.agents.core.health import last_successful_schedule_run
from app.agents.core.scheduler import next_scheduled_at
from app.agents.models import Agent, AgentRun, AgentTimelineBlockPublic, LlmJob

_PLANNED_RUN_ID = uuid.UUID(int=0)


def _day_bounds(now: datetime) -> tuple[datetime, datetime]:
    # UTC calendar day, same simplification as the rest of the agents
    # platform's "today" computations — not the browser's local day.
    start = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC)
    return start, start + timedelta(days=1)


def build_timeline(session: Session, now: datetime) -> list[AgentTimelineBlockPublic]:
    start_of_day, end_of_day = _day_bounds(now)
    agents = session.exec(select(Agent).order_by(col(Agent.name))).all()
    agents_by_id = {a.id: a for a in agents}

    runs = session.exec(
        select(AgentRun).where(
            col(AgentRun.started_at) >= start_of_day,
            col(AgentRun.started_at) < end_of_day,
        )
    ).all()
    run_ids = [r.id for r in runs]
    local_worker_run_ids: set[uuid.UUID] = set()
    if run_ids:
        local_worker_run_ids = {
            job.run_id
            for job in session.exec(
                select(LlmJob).where(col(LlmJob.run_id).in_(run_ids))
            ).all()
        }

    blocks: list[AgentTimelineBlockPublic] = []
    for run in runs:
        agent = agents_by_id.get(run.agent_id)
        if agent is None:
            continue
        kind: Literal["cloud", "local_worker", "failed"]
        if run.status == "failed":
            kind = "failed"
            label = f"Failed · {run.error or 'see run detail'}"
        elif run.id in local_worker_run_ids:
            kind = "local_worker"
            label = "Ran on your PC"
        else:
            kind = "cloud"
            label = "Ran in the cloud"
        blocks.append(
            AgentTimelineBlockPublic(
                agent_id=agent.id,
                agent_name=agent.name,
                agent_slug=agent.slug,
                run_id=run.id,
                kind=kind,
                started_at=run.started_at,
                finished_at=run.finished_at,
                label=label,
            )
        )

    # One planned block per scheduled, non-paused agent whose next due
    # slot falls later today and hasn't started yet — display-only, same
    # "for display only" caveat as next_scheduled_at itself.
    for agent in agents:
        if agent.schedule is None or agent.status == "paused":
            continue
        last_success = last_successful_schedule_run(session, agent)
        next_at = next_scheduled_at(agent, now, last_success)
        if next_at is None or not (start_of_day <= next_at < end_of_day):
            continue
        if next_at <= now:
            continue  # already due — a real run block covers it, or it's late
        blocks.append(
            AgentTimelineBlockPublic(
                agent_id=agent.id,
                agent_name=agent.name,
                agent_slug=agent.slug,
                run_id=_PLANNED_RUN_ID,
                kind="planned",
                started_at=next_at,
                finished_at=None,
                label="Planned",
            )
        )

    blocks.sort(key=lambda b: b.started_at)
    return blocks
