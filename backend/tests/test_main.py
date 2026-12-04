import uuid
from unittest.mock import patch

from sqlmodel import Session, col, select

from app.agents.meteo import client as meteo_client
from app.agents.models import Agent, AgentRun
from app.main import _run_scheduled_agent
from tests.utils.agent import create_test_agent
from tests.utils.open_meteo import RAW_FORECAST


def _meteo_agent(db: Session) -> Agent:
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    agent.mode = "live"
    agent.schedule = {
        **(agent.schedule or {}),
        "daily_at": "00:00",
        "cooldown_minutes": 0,
    }
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def test_run_scheduled_agent_runs_a_due_agent(db: Session) -> None:
    agent = _meteo_agent(db)

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        _run_scheduled_agent(agent.id)

    run = db.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent.id, AgentRun.trigger == "schedule")
        .order_by(col(AgentRun.started_at).desc())
    ).first()
    assert run is not None
    assert run.status == "succeeded"


def test_run_scheduled_agent_ignores_unknown_id() -> None:
    # Must not raise even if the agent row no longer exists.
    _run_scheduled_agent(uuid.uuid4())


def test_run_scheduled_agent_ignores_unregistered_agent(db: Session) -> None:
    agent = create_test_agent(db, schedule={"daily_at": "00:00"})

    # Must not raise: no handler is registered for this random test agent.
    _run_scheduled_agent(agent.id)
