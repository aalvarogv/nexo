from typing import Any

from sqlmodel import col, select

from app.agents.core.health import check_agent_health
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.models import Agent, AgentRun
from app.models import get_datetime_utc

# See docs/agents/centinela.md "Actions and autonomy": anything else
# (pausing agents, changing their config) falls back to forbidden (level 4)
# in the rules engine, by design — Centinela only reads and reports.
SCAN_AGENTS = "scan_agents"
SAVE_HEALTH_REPORT = "save_health_report"
NOTIFY_STALLED_AGENTS = "notify_stalled_agents"


@register_agent("centinela")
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
    for scanned_agent in agents:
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

    with step_logger.step("Save health report") as step:
        report = {
            "checked_at": now.isoformat(),
            "checked": checked,
            "stalled": stalled,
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

    if stalled:
        with step_logger.step("Notify stalled agents") as step:
            names = ", ".join(entry["name"] for entry in stalled)
            notify_gate = propose_action(
                session,
                agent,
                run,
                NOTIFY_STALLED_AGENTS,
                f"Gone quiet: {names}",
            )
            notify_gate.execute(lambda: None)
            step.detail = f"Notified about {len(stalled)} stalled agent(s)"

    summary = (
        f"{len(stalled)} of {len(checked)} scheduled agents stalled"
        if checked
        else "No scheduled agents to check"
    )
    return AgentRunResult(summary=summary, output=output)
