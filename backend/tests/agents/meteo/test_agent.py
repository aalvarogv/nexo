from unittest.mock import patch

import httpx
import pytest
from sqlmodel import Session, col, delete, select

from app.agents.core.runner import run_agent
from app.agents.meteo import client
from app.agents.models import Agent, AgentRun, AgentRunStep
from tests.utils.met_norway import RAW_MET_NORWAY_FORECAST
from tests.utils.open_meteo import RAW_FORECAST


@pytest.fixture
def meteo_agent(db: Session) -> Agent:
    # Seeded once per test session by init_db (app.agents.core.seed);
    # reset its status so tests don't depend on run order. Meteo's own
    # schedule now opts "manual" into its cooldown too
    # (`manual_respects_cooldown`, see docs/agents/meteo.md) — a leftover
    # run from another test in this session-scoped, unrolled-back `db`
    # (ADR 0014) would otherwise make a later manual run here raise
    # `AgentCooldownError`, the same leak `tests/agents/test_api.py`'s own
    # `_meteo_agent` already guards against.
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    db.add(agent)
    db.execute(delete(AgentRun).where(col(AgentRun.agent_id) == agent.id))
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
    with patch.object(client, "_request", side_effect=httpx.HTTPError("boom")):
        run = run_agent(db, meteo_agent, trigger="manual")

    assert run.status == "failed"
    assert run.error == "Open-Meteo request failed: boom"
    assert run.retryable is True
    # A bare httpx.HTTPError (this test's stand-in) matches none of the
    # catalogue's specific causes — unlike a real HTTPStatusError/
    # TimeoutException/NetworkError, which test_runner.py covers.
    assert run.error_type is None

    db.refresh(meteo_agent)
    assert meteo_agent.status == "error"

    steps = db.exec(
        select(AgentRunStep)
        .where(AgentRunStep.run_id == run.id)
        .order_by(col(AgentRunStep.started_at))
    ).all()
    assert [s.name for s in steps] == ["Load configuration", "Fetch forecast"]
    assert steps[-1].status == "failed"


def test_run_meteo_falls_back_to_met_norway_on_a_429(
    db: Session, meteo_agent: Agent
) -> None:
    response = httpx.Response(429, headers={}, request=httpx.Request("GET", "x"))
    error = httpx.HTTPStatusError(
        "rate limited", request=response.request, response=response
    )
    with (
        patch.object(client, "_request", side_effect=error),
        patch.object(
            client,
            "fetch_met_norway_forecast",
            return_value=RAW_MET_NORWAY_FORECAST,
        ),
    ):
        run = run_agent(db, meteo_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    assert run.output["provider"] == "met-norway"
    assert len(run.output["days"]) == 3
