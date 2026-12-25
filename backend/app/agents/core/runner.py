import logging
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlmodel import Session, col, select

from app.agents.core.errors import (
    RetryableFetchError,
    classify_run_error,
    log_run_failure,
    public_error_message,
    redacted_traceback,
)
from app.agents.core.registry import get_agent_handler
from app.agents.models import Agent, AgentRun, AgentRunStep
from app.models import get_datetime_utc

logger = logging.getLogger(__name__)

DEFAULT_COOLDOWN_MINUTES = 30
DEFAULT_RUNNING_TIMEOUT_MINUTES = 15


class AgentPausedError(RuntimeError):
    pass


class AgentNotRegisteredError(RuntimeError):
    pass


class AgentAlreadyRunningError(RuntimeError):
    pass


class AgentCooldownError(RuntimeError):
    pass


class StepLogger:
    """Logs the named steps of a single run as `AgentRunStep` rows."""

    def __init__(self, session: Session, run: AgentRun) -> None:
        self.session = session
        self._session = session
        self._run = run

    @contextmanager
    def step(self, name: str) -> Generator[AgentRunStep]:
        step = AgentRunStep(run_id=self._run.id, name=name)
        self._session.add(step)
        self._session.commit()
        try:
            yield step
        except Exception as exc:
            step.status = "failed"
            step.detail = public_error_message(exc)
            step.finished_at = get_datetime_utc()
            self._session.add(step)
            self._session.commit()
            logger.error(
                "Step %s (run %s) failed\n%s",
                name,
                self._run.id,
                redacted_traceback(exc),
            )
            raise
        else:
            step.status = "succeeded"
            step.finished_at = get_datetime_utc()
            self._session.add(step)
            self._session.commit()


def _reclaim_orphaned_run(session: Session, agent: Agent, now: datetime) -> None:
    """Frees `agent` if it has been stuck in `running` past its timeout.

    The most likely cause is a backend restart mid-run (e.g. a Render
    redeploy) that never got to mark the run finished. Without this, such
    an agent would never run again.
    """
    if agent.status != "running":
        return

    stuck_run = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id, AgentRun.status == "running")
        .order_by(col(AgentRun.started_at).desc())
        .limit(1)
    ).first()

    timeout_minutes = agent.limits.get(
        "running_timeout_minutes", DEFAULT_RUNNING_TIMEOUT_MINUTES
    )
    if stuck_run is not None and now - stuck_run.started_at < timedelta(
        minutes=timeout_minutes
    ):
        return  # still legitimately running

    if stuck_run is not None:
        stuck_run.status = "failed"
        stuck_run.error = "Didn't finish in time — likely a backend restart mid-run."
        stuck_run.error_type = "stalled"
        stuck_run.finished_at = now
        session.add(stuck_run)

    agent.status = "idle"
    session.add(agent)
    session.commit()


def in_cooldown(session: Session, agent: Agent, now: datetime) -> bool:
    cooldown_minutes = (agent.schedule or {}).get(
        "cooldown_minutes", DEFAULT_COOLDOWN_MINUTES
    )
    last_run = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id, col(AgentRun.finished_at).is_not(None))
        .order_by(col(AgentRun.finished_at).desc())
        .limit(1)
    ).first()
    if last_run is None or last_run.finished_at is None:
        return False
    return now - last_run.finished_at < timedelta(minutes=cooldown_minutes)


def _claim_agent(session: Session, agent: Agent) -> bool:
    """Moves `agent` from any non-running status into `running`.

    This is a conditional `UPDATE`, not a read-then-write: the deployed
    backend runs multiple worker processes (see ADR 0001), so a plain
    `if agent.status != "running"` check would race and could let two of
    them both start a run for the same agent. The `UPDATE`'s `WHERE` clause
    takes the row lock immediately on execution, before this transaction
    commits, so a concurrent caller's identical `UPDATE` blocks until this
    one commits (together with the new `AgentRun` row, see `run_agent`)
    and then matches zero rows.
    """
    result = session.exec(
        update(Agent)
        .where(col(Agent.id) == agent.id)
        .where(col(Agent.status) != "running")
        .values(status="running")
    )
    if result.rowcount != 1:
        return False
    agent.status = "running"
    return True


def run_agent(
    session: Session, agent: Agent, trigger: str, *, now: datetime | None = None
) -> AgentRun:
    """Executes one run of `agent`, logging the run and its steps.

    The agent's own implementation never executes outside this function:
    it only reports steps and returns an outcome, so every run is logged
    the same way regardless of what the agent does. `now` is accepted
    explicitly (defaulting to the real current time) so the scheduling
    guards below stay testable without mocking the clock.
    """
    now = now or get_datetime_utc()

    if agent.status == "paused":
        raise AgentPausedError(f"agent '{agent.slug}' is paused")

    handler = get_agent_handler(agent.slug)
    if handler is None:
        raise AgentNotRegisteredError(f"no handler registered for agent '{agent.slug}'")

    _reclaim_orphaned_run(session, agent, now)

    # `manual` bypasses the cooldown by default (ADR 0003: "Run now"
    # should never silently no-op for the owner) — except for an agent
    # whose own schedule opts in with `manual_respects_cooldown` (Meteo,
    # see docs/agents/meteo.md), because there the cooldown is protecting
    # a shared external rate limit from the owner's own clicking, not
    # just guarding against duplicate automatic triggers.
    automatic_trigger = trigger in ("schedule", "event")
    manual_respects_cooldown = trigger == "manual" and bool(
        (agent.schedule or {}).get("manual_respects_cooldown")
    )
    if (automatic_trigger or manual_respects_cooldown) and in_cooldown(
        session, agent, now
    ):
        raise AgentCooldownError(f"agent '{agent.slug}' is in its post-run cooldown")

    if not _claim_agent(session, agent):
        raise AgentAlreadyRunningError(f"agent '{agent.slug}' is already running")

    run = AgentRun(agent_id=agent.id, trigger=trigger)
    session.add(run)
    session.add(agent)
    session.commit()
    session.refresh(run)

    step_logger = StepLogger(session, run)
    try:
        # Boundary of the agent's own code: any failure here must become
        # a logged, failed run rather than an unhandled exception.
        result = handler(step_logger, agent, run)
    except Exception as exc:
        run.status = "failed"
        run.error = public_error_message(exc)
        run.error_type = classify_run_error(exc)
        run.finished_at = get_datetime_utc()
        agent.status = "error"
        if isinstance(exc, RetryableFetchError):
            run.retryable = True
            run.retry_after_seconds = exc.retry_after_seconds
        log_run_failure(agent.slug, run.id, exc)
    else:
        run.status = "succeeded"
        run.summary = result.summary
        run.output = result.output
        run.finished_at = get_datetime_utc()
        agent.status = "idle"

    session.add(run)
    session.add(agent)
    session.commit()
    session.refresh(run)
    return run
