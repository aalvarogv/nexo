from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlmodel import Session, select

from app.agents.core.llm import claim_next_llm_job, complete_llm_job, request_completion
from app.agents.models import AgentRun, LlmJob
from app.core.config import settings
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _Diagnosis(BaseModel):
    action: str


@pytest.fixture(autouse=True)
def _drain_pending_llm_jobs(db: Session) -> None:
    while claim_next_llm_job(db) is not None:
        pass


def _queue_a_job(db: Session, prompt: str = "diagnose this") -> LlmJob:
    agent = create_test_agent(db)
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    request_completion(
        db, agent, run, prompt=prompt, response_model=_Diagnosis, sensitivity="private"
    )
    db.commit()
    jobs = list(db.exec(select(LlmJob)))
    return next(j for j in jobs if j.prompt == prompt)


def test_claim_without_a_token_is_rejected(client: TestClient) -> None:
    response = client.post(f"{settings.API_V1_STR}/agents/llm-jobs/claim")
    assert response.status_code == 403


def test_claim_with_the_wrong_token_is_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/claim",
        headers={"X-Worker-Token": "wrong"},
    )
    assert response.status_code == 403


def test_claim_returns_the_oldest_pending_job(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    job = _queue_a_job(db, "first job")

    response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/claim",
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(job.id)
    assert body["prompt"] == "first job"
    assert body["response_schema"] == _Diagnosis.model_json_schema()


def test_claim_returns_null_when_nothing_is_pending(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/claim",
        headers={"X-Worker-Token": "the-real-token"},
    )
    assert response.status_code == 200
    assert response.json() is None


def test_complete_marks_a_claimed_job_done(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    headers = {"X-Worker-Token": "the-real-token"}
    _queue_a_job(db)
    claim_response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/claim", headers=headers
    )
    job_id = claim_response.json()["id"]

    complete_response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/{job_id}/complete",
        headers=headers,
        json={"result": {"action": "re_enable"}, "error": None},
    )

    assert complete_response.status_code == 204
    db.expire_all()
    job = db.get(LlmJob, job_id)
    assert job is not None
    assert job.status == "done"
    assert job.result == {"action": "re_enable"}


def test_complete_a_job_that_was_never_claimed_returns_409(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    job = _queue_a_job(db)

    response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/{job.id}/complete",
        headers={"X-Worker-Token": "the-real-token"},
        json={"result": {"action": "x"}, "error": None},
    )

    assert response.status_code == 409


def test_complete_an_unknown_job_returns_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    response = client.post(
        f"{settings.API_V1_STR}/agents/llm-jobs/00000000-0000-0000-0000-000000000000/complete",
        headers={"X-Worker-Token": "the-real-token"},
        json={"result": None, "error": "boom"},
    )
    assert response.status_code == 404


def test_local_worker_status_is_online_with_nothing_pending(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/agents/llm-jobs/status",
        headers=superuser_token_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["offline"] is False
    assert body["pending_since"] is None


def test_local_worker_status_flags_a_long_pending_job_as_offline(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    job = _queue_a_job(db, prompt="an old one")
    job.created_at = get_datetime_utc() - timedelta(hours=19)  # past the default 18h
    db.add(job)
    db.commit()

    try:
        response = client.get(
            f"{settings.API_V1_STR}/agents/llm-jobs/status",
            headers=superuser_token_headers,
        )

        assert response.status_code == 200
        body = response.json()
        assert body["offline"] is True
        assert body["pending_since"] is not None
    finally:
        complete_llm_job(db, job, result={"action": "x"})
