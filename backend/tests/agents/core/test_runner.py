import pytest
from sqlmodel import Session, col, select

from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.runner import (
    AgentNotRegisteredError,
    AgentPausedError,
    StepLogger,
    run_agent,
)
from app.agents.models import Agent, AgentRunStep
from tests.utils.agent import create_test_agent


def test_run_agent_succeeds_and_logs_steps(db: Session) -> None:
    agent = create_test_agent(db)

    @register_agent(agent.slug)
    def handler(step_logger: StepLogger, _agent: Agent) -> AgentRunResult:
        with step_logger.step("fetch"):
            pass
        with step_logger.step("save") as step:
            step.detail = "saved 1 item"
        return AgentRunResult(summary="ok", output={"count": 1})

    run = run_agent(db, agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.summary == "ok"
    assert run.output == {"count": 1}
    assert run.finished_at is not None

    db.refresh(agent)
    assert agent.status == "idle"

    steps = db.exec(
        select(AgentRunStep)
        .where(AgentRunStep.run_id == run.id)
        .order_by(col(AgentRunStep.started_at))
    ).all()
    assert [s.name for s in steps] == ["fetch", "save"]
    assert all(s.status == "succeeded" for s in steps)
    assert steps[1].detail == "saved 1 item"


def test_run_agent_fails_and_marks_step_failed(db: Session) -> None:
    agent = create_test_agent(db)

    @register_agent(agent.slug)
    def handler(step_logger: StepLogger, _agent: Agent) -> AgentRunResult:
        with step_logger.step("fetch"):
            raise ValueError("network down")

    run = run_agent(db, agent, trigger="manual")

    assert run.status == "failed"
    assert run.error == "network down"

    db.refresh(agent)
    assert agent.status == "error"

    steps = db.exec(select(AgentRunStep).where(AgentRunStep.run_id == run.id)).all()
    assert len(steps) == 1
    assert steps[0].status == "failed"
    assert steps[0].detail == "network down"


def test_run_agent_raises_when_paused(db: Session) -> None:
    agent = create_test_agent(db, status="paused")

    with pytest.raises(AgentPausedError):
        run_agent(db, agent, trigger="manual")


def test_run_agent_raises_when_not_registered(db: Session) -> None:
    agent = create_test_agent(db)

    with pytest.raises(AgentNotRegisteredError):
        run_agent(db, agent, trigger="manual")
