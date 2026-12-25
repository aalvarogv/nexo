import uuid
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import col, select

from app.agents.centinela.playbooks import (
    HealthScenario,
    PlaybookAction,
    consecutive_failures,
    decide_playbook_action,
    last_run_was_transient_failure,
    retrigger_proposed_today,
)
from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import register_action_executor
from app.agents.core.health import AgentHealth, check_agent_health
from app.agents.core.llm import check_local_worker_health, request_completion
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger, run_agent
from app.agents.models import Agent, AgentRun, ProposedAction
from app.models import get_datetime_utc

# See docs/agents/centinela.md "Actions and autonomy": anything else
# (changing another agent's schedule or config) falls back to forbidden
# (level 4) in the rules engine, by design.
SCAN_AGENTS = "scan_agents"
SAVE_HEALTH_REPORT = "save_health_report"
NOTIFY_STALLED_AGENTS = "notify_stalled_agents"
RETRIGGER_SCHEDULE = "retrigger_schedule"
CIRCUIT_BREAKER_PAUSE = "circuit_breaker_pause"
PROPOSE_REENABLE = "propose_reenable"
NOTIFY_LOCAL_WORKER_OFFLINE = "notify_local_worker_offline"

PAUSED_BY_CENTINELA_KEY = "paused_by_centinela"
PAUSED_BY_CENTINELA_AT_KEY = "paused_by_centinela_at"


class Diagnosis(BaseModel):
    """What the optional LLM diagnosis may recommend — never anything
    outside `PlaybookAction`'s four names, enforced by this field's own
    type, not by trusting the prompt. Purely informational (level 0):
    Centinela's own deterministic playbook decision is what actually
    runs, regardless of what this says.
    """

    action: PlaybookAction
    reasoning: str


class ReenablePayload(BaseModel):
    """What `propose_reenable` carries — also the contract an owner's edit
    is validated against in the approvals inbox. `agent_id` is read-only:
    approving may not redirect the action to a different agent.
    """

    agent_id: uuid.UUID = Field(
        title="Agent to re-enable", json_schema_extra={"readOnly": True}
    )


class ReenablePreconditionError(ActionPreconditionError):
    pass


# Operational data about Nexo itself, never personal — same as the
# agent's own data sensitivity, declared here so it holds even if that
# default ever changes.
@register_action_executor(
    PROPOSE_REENABLE, payload_model=ReenablePayload, sensitivity="public"
)
def _execute_reenable(
    session: Any, _agent: Agent, _run: AgentRun, proposed_action: ProposedAction
) -> None:
    """Re-checks, at execution time, that the target still exists and is
    still paused by Centinela — the owner may approve hours later, after
    pausing or resuming it by hand. Doesn't commit: `decide_approval`
    commits the effect together with the approval's final status.
    """
    payload = proposed_action.payload or {}
    agent_id = payload.get("agent_id")
    if agent_id is None:
        raise ReenablePreconditionError("the re-enable payload has no agent_id")
    target = session.get(Agent, uuid.UUID(agent_id))
    if target is None:
        raise ReenablePreconditionError(f"agent {agent_id} no longer exists")
    if not target.config.get(PAUSED_BY_CENTINELA_KEY):
        raise ReenablePreconditionError(
            f"{target.name} is no longer paused by Centinela"
        )
    target.status = "idle"
    config = dict(target.config)
    config.pop(PAUSED_BY_CENTINELA_KEY, None)
    config.pop(PAUSED_BY_CENTINELA_AT_KEY, None)
    target.config = config
    session.add(target)


def _worth_notifying(scanned_agent: Agent, health: AgentHealth, now: datetime) -> bool:
    """Whether a stalled agent belongs in "Notify stalled agents", not just
    in the report's own `stalled` list (`health.stalled` already gates
    both). An agent's own `config["notify_after_minutes"]` raises that bar
    further — Meteo sets it to 12h, since a 429 or network blip is
    transient, not evidence it's actually stuck (docs/agents/centinela.md,
    docs/agents/meteo.md). Agents that don't set it notify as soon as
    they're stalled, unchanged.
    """
    notify_after = scanned_agent.config.get("notify_after_minutes")
    if notify_after is None:
        return True
    return health.due_at is not None and now - health.due_at >= timedelta(
        minutes=notify_after
    )


def _build_scenario(
    session: Any,
    agent: Agent,
    scanned_agent: Agent,
    health: AgentHealth,
    now: datetime,
) -> HealthScenario:
    paused_by_centinela = bool(scanned_agent.config.get(PAUSED_BY_CENTINELA_KEY))
    hours_since_paused = None
    if paused_by_centinela:
        paused_at_raw = scanned_agent.config.get(PAUSED_BY_CENTINELA_AT_KEY)
        if paused_at_raw:
            paused_at = datetime.fromisoformat(paused_at_raw)
            hours_since_paused = (now - paused_at).total_seconds() / 3600
    return HealthScenario(
        stalled=health.stalled,
        never_succeeded=health.last_success_at is None,
        consecutive_failures=consecutive_failures(session, scanned_agent),
        status=scanned_agent.status,
        paused_by_centinela=paused_by_centinela,
        hours_since_paused=hours_since_paused,
        retriggered_today=retrigger_proposed_today(session, agent, scanned_agent, now),
        transient_failure=last_run_was_transient_failure(session, scanned_agent),
    )


def _diagnose(
    session: Any,
    agent: Agent,
    run: AgentRun,
    scanned_agent: Agent,
    scenario: HealthScenario,
) -> Diagnosis | None:
    """Level 0, inform only — see `Diagnosis`. Skipped unless the owner
    opted in (`config["llm_diagnosis_enabled"]`) and there's actually
    something worth asking about; a healthy agent never generates a call.
    """
    worth_asking = (
        scenario.stalled
        or scenario.consecutive_failures > 0
        or scenario.paused_by_centinela
    )
    if not agent.config.get("llm_diagnosis_enabled") or not worth_asking:
        return None
    prompt = (
        f"Agent '{scanned_agent.name}' health scenario: stalled={scenario.stalled}, "
        f"never had a successful run={scenario.never_succeeded}, "
        f"consecutive failed runs={scenario.consecutive_failures}, "
        f"status={scenario.status}, paused by Centinela={scenario.paused_by_centinela}, "
        f"hours since paused={scenario.hours_since_paused}. "
        "Which single action from the catalogue (retrigger_schedule, "
        "circuit_breaker_pause, propose_reenable, none) would you "
        "recommend, and why?"
    )
    return request_completion(
        session,
        agent,
        run,
        prompt=prompt,
        response_model=Diagnosis,
        sensitivity="public",
    )


def _local_worker_offline_already_notified(
    session: Any, centinela: Agent, kind: str, item_id: uuid.UUID
) -> bool:
    """Whether Centinela already notified about this exact job/draft —
    same "look at my own past proposed actions" pattern as
    `playbooks.retrigger_proposed_today`. One notification per item, not
    per run: the same unresolved backlog item doesn't renotify every run,
    but a different item (or this one again, if it's ever re-queued)
    does — which is exactly "resolved once the worker picks it up".
    """
    rows = session.exec(
        select(ProposedAction)
        .join(AgentRun, col(ProposedAction.run_id) == col(AgentRun.id))
        .where(
            col(AgentRun.agent_id) == centinela.id,
            col(ProposedAction.action_type) == NOTIFY_LOCAL_WORKER_OFFLINE,
        )
    ).all()
    return any(
        row.payload is not None
        and row.payload.get("kind") == kind
        and row.payload.get("item_id") == str(item_id)
        for row in rows
    )


@register_agent("centinela", data_sensitivity="public")
def run_centinela(
    step_logger: StepLogger, agent: Agent, run: AgentRun
) -> AgentRunResult:
    session = step_logger.session
    now = get_datetime_utc()

    with step_logger.step("Scan agents") as step:
        scan_gate = propose_action(
            session,
            agent,
            run,
            SCAN_AGENTS,
            "Check every scheduled agent's last successful run",
        )
        agents = scan_gate.execute(
            lambda: session.exec(select(Agent).order_by(col(Agent.name))).all()
        )
        if agents is None:
            raise RuntimeError("scan_agents was not executed (unexpected)")
        step.detail = f"Scanned {len(agents)} agents"

    checked: list[dict[str, Any]] = []
    stalled: list[dict[str, Any]] = []
    notify_worthy: list[dict[str, Any]] = []
    playbook_actions: list[dict[str, Any]] = []

    for scanned_agent in agents:
        if scanned_agent.id == agent.id:
            continue  # Centinela never plays its own playbook against itself.
        health = check_agent_health(session, scanned_agent, now)
        if health is None:
            continue
        entry = {
            "agent_id": str(scanned_agent.id),
            "slug": scanned_agent.slug,
            "name": scanned_agent.name,
            "last_success_at": (
                health.last_success_at.isoformat() if health.last_success_at else None
            ),
        }
        checked.append(entry)
        if health.stalled:
            stalled.append(entry)
            if _worth_notifying(scanned_agent, health, now):
                notify_worthy.append(entry)

        scenario = _build_scenario(session, agent, scanned_agent, health, now)
        action = decide_playbook_action(scenario)
        diagnosis = _diagnose(session, agent, run, scanned_agent, scenario)

        if action != "none":
            with step_logger.step(f"Playbook: {scanned_agent.name}") as step:
                skipped_reason = _propose_playbook_action(
                    session, agent, run, scanned_agent, action
                )
                step.detail = (
                    f"Proposed {action} for {scanned_agent.name}"
                    if skipped_reason is None
                    else f"Could not {action} for {scanned_agent.name}: {skipped_reason}"
                )
            playbook_actions.append(
                {
                    "agent_id": str(scanned_agent.id),
                    "agent_name": scanned_agent.name,
                    "action": action,
                    "skipped_reason": skipped_reason,
                    "diagnosis": diagnosis.model_dump() if diagnosis else None,
                }
            )

    with step_logger.step("Check local worker") as step:
        worker_health = check_local_worker_health(session, now)
        step.detail = (
            f"Pending since {worker_health.pending_since.isoformat()}"
            if worker_health.pending_since
            else "Nothing pending"
        )

    with step_logger.step("Save health report") as step:
        report = {
            "checked_at": now.isoformat(),
            "checked": checked,
            "stalled": stalled,
            "playbook_actions": playbook_actions,
            "local_worker": {
                "pending_since": (
                    worker_health.pending_since.isoformat()
                    if worker_health.pending_since
                    else None
                ),
                "offline": worker_health.offline,
            },
        }
        report_gate = propose_action(
            session,
            agent,
            run,
            SAVE_HEALTH_REPORT,
            f"{len(stalled)} of {len(checked)} scheduled agents stalled",
        )
        output = report_gate.execute(lambda: report)
        step.detail = f"{len(stalled)} of {len(checked)} scheduled agents stalled"

    if notify_worthy:
        with step_logger.step("Notify stalled agents") as step:
            names = ", ".join(entry["name"] for entry in notify_worthy)
            notify_gate = propose_action(
                session,
                agent,
                run,
                NOTIFY_STALLED_AGENTS,
                f"Gone quiet: {names}",
            )
            notify_gate.execute(lambda: None)
            step.detail = f"Notified about {len(notify_worthy)} stalled agent(s)"

    if (
        worker_health.offline
        and worker_health.pending_since
        and worker_health.kind
        and worker_health.item_id is not None
        and not _local_worker_offline_already_notified(
            session, agent, worker_health.kind, worker_health.item_id
        )
    ):
        with step_logger.step("Notify local worker offline") as step:
            since = worker_health.pending_since.strftime("%H:%M UTC")
            notify_gate = propose_action(
                session,
                agent,
                run,
                NOTIFY_LOCAL_WORKER_OFFLINE,
                f"Local worker offline: a private job has waited since {since}",
                payload={
                    "kind": worker_health.kind,
                    "item_id": str(worker_health.item_id),
                },
            )
            notify_gate.execute(lambda: None)
            step.detail = f"Notified: local worker offline since {since}"

    summary = (
        f"{len(stalled)} of {len(checked)} scheduled agents stalled"
        if checked
        else "No scheduled agents to check"
    )
    return AgentRunResult(summary=summary, output=output)


def _propose_playbook_action(
    session: Any,
    agent: Agent,
    run: AgentRun,
    scanned_agent: Agent,
    action: PlaybookAction,
) -> str | None:
    """Returns `None` once the action went through, or a short reason it
    could not be. For `retrigger_schedule` that nests a real `run_agent`
    call, with `trigger="schedule"` — it is standing in for the missed
    scheduled run, not a separate event — so the target being paused,
    already running, in cooldown or unregistered is an ordinary state to
    report, not a failure of Centinela's own run: those `RuntimeError`s
    are caught here rather than left to propagate into Centinela's own
    try/except in the runner. A successful run this way satisfies
    `last_successful_schedule_run` exactly like one the scheduler itself
    would have fired, so `app.agents.core.health` stops seeing it as
    stalled — it doesn't just mask the symptom until the next scan.
    """
    payload = {"agent_id": str(scanned_agent.id)}

    if action == "retrigger_schedule":
        gate = propose_action(
            session,
            agent,
            run,
            RETRIGGER_SCHEDULE,
            f"{scanned_agent.name} missed its scheduled run — retriggering it now",
            payload=payload,
        )
        try:
            gate.execute(lambda: run_agent(session, scanned_agent, "schedule"))
        except RuntimeError as exc:
            return str(exc)
    elif action == "circuit_breaker_pause":
        failures = consecutive_failures(session, scanned_agent)
        gate = propose_action(
            session,
            agent,
            run,
            CIRCUIT_BREAKER_PAUSE,
            f"{scanned_agent.name} failed its last {failures} runs in a row",
            payload=payload,
        )
        gate.execute(
            lambda: _pause_agent(session, scanned_agent, now=get_datetime_utc())
        )
    elif action == "propose_reenable":
        propose_action(
            session,
            agent,
            run,
            PROPOSE_REENABLE,
            f"{scanned_agent.name} has been paused by Centinela for over "
            "24h — propose re-enabling it",
            payload=payload,
        )
    return None


def _pause_agent(session: Any, target: Agent, *, now: datetime) -> None:
    target.status = "paused"
    config = dict(target.config)
    config[PAUSED_BY_CENTINELA_KEY] = True
    config[PAUSED_BY_CENTINELA_AT_KEY] = now.isoformat()
    target.config = config
    session.add(target)
    session.commit()
