from unittest.mock import patch

import httpx
import pytest
from sqlmodel import Session, col, select

from app.agents.core.runner import run_agent
from app.agents.meteo import client
from app.agents.models import Agent, AgentRunStep
from tests.utils.open_meteo import RAW_FORECAST


@pytest.fixture
def meteo_agent(db: Session) -> Agent:
    # Seeded once per test session by init_db (app.agents.core.seed);
    # reset its status so tests don't depend on run order.
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def test_run_meteo_succeeds_and_stores_snapshot(
    db: Session, meteo_agent: Agent
) -> None:
    with patch.object(client, "_request", return_value=RAW_FORECAST):
        run = run_agent(db, meteo_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    assert len(run.output["days"]) == 3
    assert run.output["current"]["temperature_c"] == 8.4
    assert "Madrid" in (run.summary or "")

    db.refresh(meteo_agent)
    assert meteo_agent.status == "idle"

    steps = db.exec(
        select(AgentRunStep)
        .where(AgentRunStep.run_id == run.id)
        .order_by(col(AgentRunStep.started_at))
    ).all()
    assert [s.name for s in steps] == [
        "Load configuration",
        "Fetch forecast",
        "Validate and normalise data",
        "Save forecast snapshot",
    ]
    assert all(s.status == "succeeded" for s in steps)


def test_run_meteo_fails_when_network_is_unavailable(
    db: Session, meteo_agent: Agent
) -> None:
    with (
        patch.object(client, "_request", side_effect=httpx.HTTPError("boom")),
        patch("app.agents.meteo.client.time.sleep"),
    ):
        run = run_agent(db, meteo_agent, trigger="manual")

    assert run.status == "failed"
    assert run.error == "boom"

    db.refresh(meteo_agent)
    assert meteo_agent.status == "error"

    steps = db.exec(
        select(AgentRunStep)
        .where(AgentRunStep.run_id == run.id)
        .order_by(col(AgentRunStep.started_at))
    ).all()
    assert [s.name for s in steps] == ["Load configuration", "Fetch forecast"]
    assert steps[-1].status == "failed"
