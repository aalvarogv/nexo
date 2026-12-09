import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.runner import StepLogger
from app.agents.meteo import client as meteo_client
from app.agents.models import Agent, AgentRun, Department
from app.core.config import settings
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent
from tests.utils.open_meteo import RAW_FORECAST


def _meteo_agent(db: Session) -> Agent:
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    agent.mode = "live"
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def test_read_departments(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    department = db.exec(
        select(Department).where(Department.name == "Environment")
    ).one()
    response = client.get(
        f"{settings.API_V1_STR}/agents/departments",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    names = [d["name"] for d in response.json()["data"]]
    assert "Environment" in names
    assert str(department.id) in [d["id"] for d in response.json()["data"]]


def test_read_agents_includes_meteo(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/", headers=superuser_token_headers
    )
    assert response.status_code == 200
    slugs = [a["slug"] for a in response.json()["data"]]
    assert "meteo" in slugs


def test_read_agent_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404


def test_pause_and_resume_agent(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    response = client.patch(
        f"{settings.API_V1_STR}/agents/{agent.id}",
        headers=superuser_token_headers,
        json={"status": "paused"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "paused"

    response = client.patch(
        f"{settings.API_V1_STR}/agents/{agent.id}",
        headers=superuser_token_headers,
        json={"status": "idle"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "idle"


def test_update_agent_rejects_invalid_status(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    response = client.patch(
        f"{settings.API_V1_STR}/agents/{agent.id}",
        headers=superuser_token_headers,
        json={"status": "running"},
    )
    assert response.status_code == 400


def test_run_agent_now(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        response = client.post(
            f"{settings.API_V1_STR}/agents/{agent.id}/run",
            headers=superuser_token_headers,
        )
    assert response.status_code == 200
    content = response.json()
    assert content["status"] == "succeeded"
    assert content["agent_id"] == str(agent.id)

    runs_response = client.get(
        f"{settings.API_V1_STR}/agents/{agent.id}/runs",
        headers=superuser_token_headers,
    )
    assert runs_response.status_code == 200
    assert runs_response.json()["count"] >= 1

    run_response = client.get(
        f"{settings.API_V1_STR}/agents/runs/{content['id']}",
        headers=superuser_token_headers,
    )
    assert run_response.status_code == 200
    assert len(run_response.json()["steps"]) == 4


def test_run_agent_rejects_when_paused(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)
    agent.status = "paused"
    db.add(agent)
    db.commit()

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.id}/run",
        headers=superuser_token_headers,
    )
    assert response.status_code == 409


def test_meteo_forecast_reflects_latest_successful_run(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        run_response = client.post(
            f"{settings.API_V1_STR}/agents/{agent.id}/run",
            headers=superuser_token_headers,
        )
    assert run_response.status_code == 200

    response = client.get(
        f"{settings.API_V1_STR}/agents/meteo/forecast",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["location"]["name"] == "Madrid"
    assert len(content["days"]) == 3
    assert content["current"]["temperature_c"] == 8.4
    assert content["finished_at"] is not None
    assert content["is_stale"] is False
    assert content["is_running"] is False


def test_meteo_forecast_reports_is_running(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        client.post(
            f"{settings.API_V1_STR}/agents/{agent.id}/run",
            headers=superuser_token_headers,
        )
    agent.status = "running"
    db.add(agent)
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/meteo/forecast",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["is_running"] is True


def test_agents_require_auth(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/agents/")
    assert response.status_code == 401


def test_trigger_scheduled_requires_token(client: TestClient, db: Session) -> None:
    agent = _meteo_agent(db)
    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/trigger-scheduled"
    )
    assert response.status_code == 403


def test_trigger_scheduled_rejects_wrong_token(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = _meteo_agent(db)
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/trigger-scheduled",
        headers={"X-Scheduler-Token": "wrong"},
    )
    assert response.status_code == 403


def test_trigger_scheduled_unknown_slug(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    response = client.post(
        f"{settings.API_V1_STR}/agents/does-not-exist/trigger-scheduled",
        headers={"X-Scheduler-Token": "the-real-token"},
    )
    assert response.status_code == 404


def test_trigger_scheduled_skips_when_not_due(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = _meteo_agent(db)
    agent.schedule = {**(agent.schedule or {}), "daily_at": "23:59"}
    db.add(agent)
    db.commit()
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/trigger-scheduled",
        headers={"X-Scheduler-Token": "the-real-token"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "skipped"


def test_trigger_scheduled_runs_when_due(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = _meteo_agent(db)
    # cooldown_minutes=0: an earlier test in this session may have just run
    # this same shared "meteo" agent manually; this test is only about the
    # due/not-due plumbing, not the cooldown (covered in test_runner.py).
    agent.schedule = {
        **(agent.schedule or {}),
        "daily_at": "00:00",
        "cooldown_minutes": 0,
    }
    db.add(agent)
    db.commit()
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        response = client.post(
            f"{settings.API_V1_STR}/agents/{agent.slug}/trigger-scheduled",
            headers={"X-Scheduler-Token": "the-real-token"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ran"
    assert body["run_id"] is not None


def _noop_handler(
    _step_logger: StepLogger, _agent: Agent, _run: AgentRun
) -> AgentRunResult:
    return AgentRunResult(summary="ok", output={})


def _run_count(db: Session, agent: Agent) -> int:
    db.expire_all()
    return len(db.exec(select(AgentRun).where(AgentRun.agent_id == agent.id)).all())


def test_refresh_requires_auth(client: TestClient) -> None:
    response = client.post(f"{settings.API_V1_STR}/agents/does-not-exist/refresh")
    assert response.status_code == 401


def test_refresh_unknown_agent(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/agents/does-not-exist/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404


def test_refresh_triggers_a_background_run_when_stale(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = create_test_agent(db)  # no runs yet: stale by definition
    register_agent(agent.slug)(_noop_handler)

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "refreshing"

    # The response above only proves a background task was scheduled. What
    # it ran with matters: the request's own session is already closed by
    # the time BackgroundTasks executes, so this only succeeds if the run
    # below was persisted through a separate session opened for it.
    assert _run_count(db, agent) == 1
    run = db.exec(select(AgentRun).where(AgentRun.agent_id == agent.id)).one()
    assert run.status == "succeeded"
    assert run.trigger == "event"

    db.refresh(agent)
    assert agent.status == "idle"


def test_refresh_is_a_noop_when_fresh(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = create_test_agent(db)
    register_agent(agent.slug)(_noop_handler)
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="succeeded",
            finished_at=get_datetime_utc(),
        )
    )
    db.commit()

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "fresh"
    assert _run_count(db, agent) == 1


def test_refresh_reports_running_without_duplicating(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = create_test_agent(db, status="running")
    register_agent(agent.slug)(_noop_handler)

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "running"
    assert _run_count(db, agent) == 0


def test_refresh_paused_agent_is_a_noop(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = create_test_agent(db, status="paused")  # stale: no runs yet
    register_agent(agent.slug)(_noop_handler)

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "fresh"
    assert _run_count(db, agent) == 0


def test_refresh_in_cooldown_is_a_noop(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = create_test_agent(
        db,
        config={"stale_after_minutes": 0},
        schedule={"cooldown_minutes": 30},
    )
    register_agent(agent.slug)(_noop_handler)
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="event",
            status="succeeded",
            finished_at=get_datetime_utc() - timedelta(minutes=1),
        )
    )
    db.commit()

    response = client.post(
        f"{settings.API_V1_STR}/agents/{agent.slug}/refresh",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "fresh"
    assert _run_count(db, agent) == 1
