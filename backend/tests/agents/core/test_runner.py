from datetime import timedelta

import pytest
from sqlmodel import Session, col, select

from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.runner import (
    AgentAlreadyRunningError,
    AgentCooldownError,
    AgentNotRegisteredError,
    AgentPausedError,
    StepLogger,
    run_agent,
)
from app.agents.models import Agent, AgentRun, AgentRunStep
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


def _noop_handler(
    _step_logger: StepLogger, _agent: Agent, _run: AgentRun
) -> AgentRunResult:
    return AgentRunResult(summary="ok", output={})


def test_run_agent_succeeds_and_logs_steps(db: Session) -> None:
    agent = create_test_agent(db)

    @register_agent(agent.slug)
    def handler(
        step_logger: StepLogger, _agent: Agent, _run: AgentRun
    ) -> AgentRunResult:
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
    def handler(
        step_logger: StepLogger, _agent: Agent, _run: AgentRun
    ) -> AgentRunResult:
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


def test_run_agent_raises_when_already_running(db: Session) -> None:
    agent = create_test_agent(db, status="running")
    register_agent(agent.slug)(_noop_handler)
    now = get_datetime_utc()
    in_progress = AgentRun(
        agent_id=agent.id, trigger="manual", status="running", started_at=now
    )
    db.add(in_progress)
    db.commit()

    with pytest.raises(AgentAlreadyRunningError):
        run_agent(db, agent, trigger="manual", now=now)


def test_run_agent_reclaims_orphaned_run(db: Session) -> None:
    agent = create_test_agent(db, status="running")
    register_agent(agent.slug)(_noop_handler)
    now = get_datetime_utc()
    stuck = AgentRun(
        agent_id=agent.id,
        trigger="schedule",
        status="running",
        started_at=now - timedelta(minutes=20),
    )
    db.add(stuck)
    db.commit()

    run = run_agent(db, agent, trigger="manual", now=now)

    assert run.status == "succeeded"
    db.refresh(stuck)
    assert stuck.status == "failed"
    assert stuck.error == "orphaned: exceeded running timeout"


def test_run_agent_raises_cooldown_for_automatic_triggers(db: Session) -> None:
    agent = create_test_agent(db, schedule={"cooldown_minutes": 30})
    register_agent(agent.slug)(_noop_handler)
    now = get_datetime_utc()
    recent = AgentRun(
        agent_id=agent.id,
        trigger="schedule",
        status="succeeded",
        started_at=now - timedelta(minutes=10),
        finished_at=now - timedelta(minutes=5),
    )
    db.add(recent)
    db.commit()

    with pytest.raises(AgentCooldownError):
        run_agent(db, agent, trigger="schedule", now=now)
    with pytest.raises(AgentCooldownError):
        run_agent(db, agent, trigger="event", now=now)


def test_run_agent_manual_bypasses_cooldown(db: Session) -> None:
    agent = create_test_agent(db, schedule={"cooldown_minutes": 30})
    register_agent(agent.slug)(_noop_handler)
    now = get_datetime_utc()
    recent = AgentRun(
        agent_id=agent.id,
        trigger="schedule",
        status="succeeded",
        started_at=now - timedelta(minutes=10),
        finished_at=now - timedelta(minutes=5),
    )
    db.add(recent)
    db.commit()

    run = run_agent(db, agent, trigger="manual", now=now)

    assert run.status == "succeeded"


def test_run_agent_manual_respects_cooldown_when_the_schedule_opts_in(
    db: Session,
) -> None:
    # Meteo's own opt-in (docs/agents/meteo.md): a free, rate-limited API
    # has no retry budget to spare for impatient manual clicks, unlike
    # every other agent (ADR 0003).
    agent = create_test_agent(
        db, schedule={"cooldown_minutes": 30, "manual_respects_cooldown": True}
    )
    register_agent(agent.slug)(_noop_handler)
    now = get_datetime_utc()
    recent = AgentRun(
        agent_id=agent.id,
        trigger="schedule",
        status="succeeded",
        started_at=now - timedelta(minutes=10),
        finished_at=now - timedelta(minutes=5),
    )
    db.add(recent)
    db.commit()

    with pytest.raises(AgentCooldownError):
        run_agent(db, agent, trigger="manual", now=now)
