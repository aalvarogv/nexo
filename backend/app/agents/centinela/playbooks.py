"""Centinela v2's playbook catalogue: pure decision logic over a health
scenario, kept separate from the side effects (DB queries, proposing and
executing actions) in `app.agents.centinela.agent`. This separation is
what `app.agents.core.evals` actually scores, and what the optional LLM
diagnosis (inform-only, level 0 — see `agent.py`) is checked against: it
can recommend one of these four action names, via a `Literal`-typed
Pydantic field, and nothing outside the catalogue. See
docs/decisions/0012-centinela-playbooks.md.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlmodel import Session, col, select

from app.agents.core.evals import register_eval_scorer
from app.agents.models import Agent, AgentRun, ProposedAction

PlaybookAction = Literal[
    "retrigger_schedule", "circuit_breaker_pause", "propose_reenable", "none"
]

CONSECUTIVE_FAILURES_THRESHOLD = 3
REENABLE_COOLDOWN_HOURS = 24


@dataclass
class HealthScenario:
    stalled: bool
    never_succeeded: bool
    consecutive_failures: int
    status: str
    paused_by_centinela: bool
    hours_since_paused: float | None
    retriggered_today: bool
    # Whether the agent's most recent failed run was a transient error —
    # a rate limit, timeout or network blip (`AgentRun.retryable`, see
    # app.agents.core.errors.RetryableFetchError) — rather than evidence
    # it's actually broken. Retriggering it won't help if the cause is
    # still there, and re-triggering it is itself part of what can draw a
    # 429 in the first place, so this is excluded from `retrigger_schedule`
    # below; see docs/agents/meteo.md "Limits and failure handling".
    transient_failure: bool = False


def decide_playbook_action(scenario: HealthScenario) -> PlaybookAction:
    """Checked in a fixed order.

    Any paused agent is left alone — pausing is deliberate — except a
    paused-by-Centinela one past its cooldown, which is only ever a
    re-enable candidate, never also flagged for retriggering or
    re-pausing while it's sitting out that cooldown.

    `retrigger_schedule` fires at most once per agent per day
    (`retriggered_today`): past that, a still-stalled agent falls
    through to `"none"` and relies on Centinela's own per-run "Notify
    stalled agents" step (always sent while `stalled` is true) rather
    than retrying indefinitely. It's also skipped for a `transient_failure`
    — the agent's own schedule already retries once (`retry_minutes`),
    so Centinela retriggering it too would just be another attempt
    against the same rate limit or outage.
    """
    if scenario.status == "paused":
        if (
            scenario.paused_by_centinela
            and scenario.hours_since_paused is not None
            and scenario.hours_since_paused >= REENABLE_COOLDOWN_HOURS
        ):
            return "propose_reenable"
        return "none"
    if scenario.consecutive_failures >= CONSECUTIVE_FAILURES_THRESHOLD:
        return "circuit_breaker_pause"
    if (
        scenario.stalled
        and not scenario.retriggered_today
        and not scenario.transient_failure
    ):
        return "retrigger_schedule"
    return "none"


def consecutive_failures(session: Session, agent: Agent) -> int:
    """How many of `agent`'s most recent finished runs failed in a row,
    most recent first — resets to 0 the moment a run actually succeeds.
    """
    runs = session.exec(
        select(AgentRun)
        .where(
            col(AgentRun.agent_id) == agent.id,
            col(AgentRun.status).in_(("succeeded", "failed")),
        )
        .order_by(col(AgentRun.started_at).desc())
    ).all()
    count = 0
    for run in runs:
        if run.status != "failed":
            break
        count += 1
    return count


def last_run_was_transient_failure(session: Session, agent: Agent) -> bool:
    """Whether `agent`'s most recent finished run failed with a transient
    error (`AgentRun.retryable`) — see `HealthScenario.transient_failure`.
    """
    last_run = session.exec(
        select(AgentRun)
        .where(
            col(AgentRun.agent_id) == agent.id,
            col(AgentRun.status).in_(("succeeded", "failed")),
        )
        .order_by(col(AgentRun.started_at).desc())
        .limit(1)
    ).first()
    return last_run is not None and last_run.status == "failed" and last_run.retryable


def retrigger_proposed_today(
    session: Session, centinela: Agent, scanned_agent: Agent, now: datetime
) -> bool:
    """Whether Centinela has already proposed `retrigger_schedule` for
    `scanned_agent` today (UTC calendar day — only a cap against
    hammering the same agent on repeated runs, not a precise clock) —
    the once-per-day limit `decide_playbook_action` enforces.
    """
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = session.exec(
        select(ProposedAction)
        .join(AgentRun, col(ProposedAction.run_id) == col(AgentRun.id))
        .where(
            col(AgentRun.agent_id) == centinela.id,
            col(ProposedAction.action_type) == "retrigger_schedule",
            col(ProposedAction.created_at) >= today_start,
        )
    ).all()
    return any(
        row.payload is not None and row.payload.get("agent_id") == str(scanned_agent.id)
        for row in rows
    )


@register_eval_scorer("centinela")
def _score_centinela_playbook(input: dict) -> dict:
    return {"action": decide_playbook_action(HealthScenario(**input))}
