from collections.abc import Generator
from contextlib import contextmanager

from sqlmodel import Session

from app.agents.core.registry import get_agent_handler
from app.agents.models import Agent, AgentRun, AgentRunStep
from app.models import get_datetime_utc


class AgentPausedError(RuntimeError):
    pass


class AgentNotRegisteredError(RuntimeError):
    pass


class StepLogger:
    """Logs the named steps of a single run as `AgentRunStep` rows."""

    def __init__(self, session: Session, run: AgentRun) -> None:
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
            step.detail = str(exc)[:255]
            step.finished_at = get_datetime_utc()
            self._session.add(step)
            self._session.commit()
            raise
        else:
            step.status = "succeeded"
            step.finished_at = get_datetime_utc()
            self._session.add(step)
            self._session.commit()


def run_agent(session: Session, agent: Agent, trigger: str) -> AgentRun:
    """Executes one run of `agent`, logging the run and its steps.

    The agent's own implementation never executes outside this function:
    it only reports steps and returns an outcome, so every run is logged
    the same way regardless of what the agent does.
    """
    if agent.status == "paused":
        raise AgentPausedError(f"agent '{agent.slug}' is paused")

    handler = get_agent_handler(agent.slug)
    if handler is None:
        raise AgentNotRegisteredError(f"no handler registered for agent '{agent.slug}'")

    run = AgentRun(agent_id=agent.id, trigger=trigger)
    agent.status = "running"
    session.add(run)
    session.add(agent)
    session.commit()
    session.refresh(run)

    step_logger = StepLogger(session, run)
    try:
        # Boundary of the agent's own code: any failure here must become
        # a logged, failed run rather than an unhandled exception.
        result = handler(step_logger, agent)
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:255]
        run.finished_at = get_datetime_utc()
        agent.status = "error"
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
