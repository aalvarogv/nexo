import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, select

from app.agents.core.messaging import publish_message
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.runner import StepLogger
from app.agents.meteo import client as meteo_client
from app.agents.models import Agent, AgentRun, Department, Notification
from app.core.config import settings
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent
from tests.utils.open_meteo import RAW_FORECAST


def _meteo_agent(db: Session) -> Agent:
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    agent.mode = "live"
    db.add(agent)
    # `db` is session-scoped and shared across the whole test run (ADR
    # 0014), so another file's own real run against this same "meteo" row
    # (e.g. Centinela's retrigger tests, `tests/agents/centinela/test_agent.py`)
    # would otherwise leak in here — in particular as a successful
    # `trigger="schedule"` run, which made `test_trigger_due_runs_when_due`
    # below order-dependent: `last_successful_schedule_run` found it and
    # read today's real occurrence as already handled.
    db.execute(delete(AgentRun).where(col(AgentRun.agent_id) == agent.id))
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


def test_read_agents_overview_includes_meteo_with_computed_fields(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="succeeded",
            finished_at=get_datetime_utc(),
        )
    )
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/overview", headers=superuser_token_headers
    )
    assert response.status_code == 200
    meteo = next(a for a in response.json()["data"] if a["slug"] == "meteo")
    assert meteo["last_run_status"] == "succeeded"
    assert meteo["last_run_at"] is not None
    assert meteo["current_step"] is None


def test_read_agent_handoffs(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    pat = create_test_agent(db)
    florentino = create_test_agent(db)
    publish_message(db, pat, florentino, "job_mail", {})
    publish_message(db, pat, florentino, "job_mail", {})

    response = client.get(
        f"{settings.API_V1_STR}/agents/handoffs", headers=superuser_token_headers
    )
    assert response.status_code == 200
    data = response.json()["data"]
    handoff = next(
        h
        for h in data
        if h["from_agent"] == pat.name and h["to_agent"] == florentino.name
    )
    assert handoff == {
        "from_agent": pat.name,
        "to_agent": florentino.name,
        "event_type": "job_mail",
        "count": 2,
    }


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
    proposed_actions = run_response.json()["proposed_actions"]
    assert [a["action_type"] for a in proposed_actions] == [
        "fetch_forecast",
        "store_forecast_snapshot",
    ]
    assert all(a["decision"] in ("informed", "executed") for a in proposed_actions)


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


def test_meteo_forecast_still_serves_the_last_good_snapshot_after_a_later_failure(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        client.post(
            f"{settings.API_V1_STR}/agents/{agent.id}/run",
            headers=superuser_token_headers,
        )

    # A later attempt failed (429/timeout/network, see
    # docs/agents/meteo.md "Limits and failure handling") — the forecast
    # endpoint must keep serving the last good snapshot, never an error,
    # as long as one exists.
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="schedule",
            status="failed",
            error="Open-Meteo returned 429",
            retryable=True,
            finished_at=get_datetime_utc(),
        )
    )
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/meteo/forecast",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["location"]["name"] == "Madrid"
    assert content["current"]["temperature_c"] == 8.4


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


def _entry(body: dict, slug: str) -> dict:
    return next(entry for entry in body["data"] if entry["slug"] == slug)


def test_trigger_due_requires_token(client: TestClient, db: Session) -> None:
    _meteo_agent(db)
    response = client.post(f"{settings.API_V1_STR}/agents/trigger-due")
    assert response.status_code == 403


def test_trigger_due_rejects_wrong_token(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _meteo_agent(db)
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    response = client.post(
        f"{settings.API_V1_STR}/agents/trigger-due",
        headers={"X-Scheduler-Token": "wrong"},
    )
    assert response.status_code == 403


def test_trigger_due_skips_when_not_due(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = _meteo_agent(db)
    agent.schedule = {**(agent.schedule or {}), "daily_at": "23:59"}
    db.add(agent)
    db.commit()
    monkeypatch.setattr(settings, "AGENT_SCHEDULER_TOKEN", "the-real-token")

    response = client.post(
        f"{settings.API_V1_STR}/agents/trigger-due",
        headers={"X-Scheduler-Token": "the-real-token"},
    )
    assert response.status_code == 200
    assert _entry(response.json(), agent.slug)["status"] == "skipped"


def test_trigger_due_runs_when_due(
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
            f"{settings.API_V1_STR}/agents/trigger-due",
            headers={"X-Scheduler-Token": "the-real-token"},
        )
    assert response.status_code == 200
    entry = _entry(response.json(), agent.slug)
    assert entry["status"] == "ran"
    assert entry["run_id"] is not None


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


def test_notifications_require_auth(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/agents/notifications")
    assert response.status_code == 401


def test_read_notifications_reports_unread_count(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    # Other tests leave their own Notification rows behind (the db fixture
    # only cleans up at the end of the whole run), so this asserts the
    # *delta* a fresh unread notification makes, not an absolute count.
    before = client.get(
        f"{settings.API_V1_STR}/agents/notifications", headers=superuser_token_headers
    ).json()

    agent = _meteo_agent(db)
    run = AgentRun(agent_id=agent.id, trigger="manual", status="succeeded")
    db.add(run)
    db.commit()
    db.refresh(run)
    db.add(
        Notification(
            agent_id=agent.id, run_id=run.id, title="Unread", body="unread body"
        )
    )
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/notifications", headers=superuser_token_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == before["count"] + 1
    assert body["unread_count"] == before["unread_count"] + 1


def test_mark_notification_read(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    agent = _meteo_agent(db)
    run = AgentRun(agent_id=agent.id, trigger="manual", status="succeeded")
    db.add(run)
    db.commit()
    db.refresh(run)
    notification = Notification(
        agent_id=agent.id, run_id=run.id, title="Title", body="Body"
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)

    response = client.post(
        f"{settings.API_V1_STR}/agents/notifications/{notification.id}/read",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["read_at"] is not None

    db.refresh(notification)
    assert notification.read_at is not None


def test_mark_notification_read_unknown_id(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/agents/notifications/{uuid.uuid4()}/read",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404


def test_read_agents_stats_includes_meteo(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/stats",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["period_days"] == 7
    slugs = {row["agent_name"] for row in body["data"]}
    assert "Meteo" in slugs


def test_read_agents_stats_rejects_an_unsupported_period(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/stats",
        headers=superuser_token_headers,
        params={"period_days": 14},
    )
    assert response.status_code == 422


def test_read_agents_stats_filters_by_department(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    environment = db.exec(
        select(Department).where(Department.name == "Environment")
    ).one()

    response = client.get(
        f"{settings.API_V1_STR}/agents/stats",
        headers=superuser_token_headers,
        params={"department_id": str(environment.id), "period_days": 30},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["period_days"] == 30
    assert all(row["department_id"] == str(environment.id) for row in body["data"])
    assert any(row["agent_name"] == "Meteo" for row in body["data"])


def test_read_agent_timeline_returns_today_and_well_shaped_blocks(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/timeline",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert "day" in body and "now" in body
    for block in body["blocks"]:
        assert block["kind"] in ("cloud", "local_worker", "failed", "planned")


def test_read_agent_timeline_requires_auth(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/agents/timeline")
    assert response.status_code == 401


def test_read_cost_usage_is_always_free(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/cost-usage",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["euros_spent_this_month"] == 0.0
    names = {m["name"] for m in body["metrics"]}
    assert {"Gemini calls", "Weather API calls", "Ollama CPU time"} <= names
    for metric in body["metrics"]:
        assert metric["tracked"] == (metric["value"] is not None)


def test_read_approvals_filters_by_resolved_since(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    # Some fixtures elsewhere in this session-scoped `db` (ADR 0014)
    # simulate an already-expired approval by setting `resolved_at` to its
    # own future `expires_at`, not to the real clock — so "the future" for
    # this assertion has to be further out than any such fixture reaches,
    # not simply `get_datetime_utc()`.
    far_future = (get_datetime_utc() + timedelta(days=365)).isoformat()
    response = client.get(
        f"{settings.API_V1_STR}/agents/approvals",
        headers=superuser_token_headers,
        params={"resolved_since": far_future},
    )
    assert response.status_code == 200
    assert response.json()["data"] == []
