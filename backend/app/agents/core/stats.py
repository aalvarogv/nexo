"""Computes the stats page's per-agent rows (architecture.md §7) live from
agent_run / proposed_action / llm_call for a given period — nothing here
is stored by hand.
"""

from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.core.evals import latest_eval_accuracy
from app.agents.core.health import check_agent_health
from app.agents.models import (
    Agent,
    AgentRun,
    AgentStatsPublic,
    LlmCall,
    ProposedAction,
)

FINISHED_STATUSES = ("succeeded", "failed")
# "approved" is a level-3 action a human let through (executed via its
# registered executor, app.agents.core.executors) — counts as executed.
EXECUTED_DECISIONS = ("executed", "approved")
# "rejected"/"expired" are a level-3 action a human (or the clock) turned
# down — both count as denied, same as an outright level-4 "denied".
# "pending_approval" counts as neither: it hasn't been decided yet.
DENIED_DECISIONS = ("denied", "rejected", "expired")


def build_agent_stats(
    session: Session, agent: Agent, since: datetime, now: datetime
) -> AgentStatsPublic:
    runs = session.exec(
        select(AgentRun).where(
            AgentRun.agent_id == agent.id, col(AgentRun.started_at) >= since
        )
    ).all()
    run_ids = [run.id for run in runs]

    finished = [run for run in runs if run.status in FINISHED_STATUSES]
    succeeded_count = sum(1 for run in finished if run.status == "succeeded")
    success_rate = succeeded_count / len(finished) if finished else None

    durations = [
        (run.finished_at - run.started_at).total_seconds()
        for run in finished
        if run.finished_at is not None
    ]
    avg_duration_seconds = sum(durations) / len(durations) if durations else None

    actions = (
        session.exec(
            select(ProposedAction).where(col(ProposedAction.run_id).in_(run_ids))
        ).all()
        if run_ids
        else []
    )
    executed_actions_count = sum(1 for a in actions if a.decision in EXECUTED_DECISIONS)
    denied_actions_count = sum(1 for a in actions if a.decision in DENIED_DECISIONS)
    rejection_rate = denied_actions_count / len(actions) if actions else None

    llm_calls = (
        session.exec(select(LlmCall).where(col(LlmCall.run_id).in_(run_ids))).all()
        if run_ids
        else []
    )
    input_tokens = sum(call.input_tokens for call in llm_calls)
    output_tokens = sum(call.output_tokens for call in llm_calls)

    health = check_agent_health(session, agent, now)

    assert agent.department is not None  # every agent has a department (FK, not null)
    return AgentStatsPublic(
        agent_id=agent.id,
        agent_name=agent.name,
        department_id=agent.department_id,
        department_name=agent.department.name,
        runs_count=len(runs),
        executed_actions_count=executed_actions_count,
        success_rate=success_rate,
        avg_duration_seconds=avg_duration_seconds,
        denied_actions_count=denied_actions_count,
        rejection_rate=rejection_rate,
        is_stalled=health.stalled if health else False,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        eval_accuracy=latest_eval_accuracy(session, agent.slug),
    )


def period_start(now: datetime, period_days: int) -> datetime:
    return now - timedelta(days=period_days)
