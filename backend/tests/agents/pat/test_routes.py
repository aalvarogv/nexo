from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, select

from app.agents.models import Agent, MailMessage
from app.core.config import settings
from app.models import Task, get_datetime_utc

URL = f"{settings.API_V1_STR}/agents/pat/mail"


@pytest.fixture
def mailbox(db: Session) -> Generator[list[MailMessage]]:
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    now = get_datetime_utc()
    rows = [
        MailMessage(
            provider_message_id=f"<{i}@example.com>",
            sender=f"s{i}@example.com",
            received_at=now - timedelta(hours=i),
            category=category,
            confidence=0.9,
            summary=f"Summary {i}",
            llm_status="not_needed",
        )
        for i, category in enumerate(["admin", "jobs", "jobs"])
    ]
    db.add_all(rows)
    db.commit()
    yield rows
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    db.commit()


@pytest.fixture
def pat_live(db: Session) -> Generator[Agent]:
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    agent.status, agent.mode = "idle", "live"
    db.add(agent)
    db.commit()
    yield agent
    agent.status, agent.mode = "idle", "dry_run"
    db.add(agent)
    db.commit()


def test_mail_list_requires_login(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


@pytest.mark.usefixtures("mailbox")
def test_lists_mail_newest_first_and_filters_by_category(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    everything = client.get(URL, headers=superuser_token_headers).json()
    jobs = client.get(
        URL, headers=superuser_token_headers, params={"category": "jobs"}
    ).json()

    assert everything["count"] == 3
    assert [m["summary"] for m in everything["data"]] == [
        "Summary 0",
        "Summary 1",
        "Summary 2",
    ]
    assert jobs["count"] == 2
    assert "provider_message_id" not in everything["data"][0]


def test_unknown_category_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        URL, headers=superuser_token_headers, params={"category": "x"}
    )

    assert response.status_code == 422


def test_mail_stats_groups_by_category_and_routing(
    db: Session,
    client: TestClient,
    superuser_token_headers: dict[str, str],
    mailbox: list[MailMessage],
) -> None:
    mailbox[1].routed_to = "florentino"
    mailbox[2].routed_to = "florentino"
    db.add_all(mailbox[1:])
    db.commit()

    response = client.get(f"{URL}/stats", headers=superuser_token_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert data["by_category"] == {"admin": 1, "jobs": 2}
    assert data["routed"] == {"florentino": 2}


@pytest.mark.usefixtures("mailbox")
def test_mail_stats_counts_vip_senders(
    db: Session,
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    no_vip = client.get(f"{URL}/stats", headers=superuser_token_headers).json()
    assert no_vip["vip_count"] == 0

    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    agent.config = {**agent.config, "vip_senders": ["s1@example.com", "@other.com"]}
    db.add(agent)
    db.commit()
    try:
        response = client.get(f"{URL}/stats", headers=superuser_token_headers)
        assert response.json()["vip_count"] == 1
    finally:
        agent.config = {k: v for k, v in agent.config.items() if k != "vip_senders"}
        db.add(agent)
        db.commit()


def test_reads_one_message_or_404(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    mailbox: list[MailMessage],
) -> None:
    found = client.get(f"{URL}/{mailbox[0].id}", headers=superuser_token_headers)
    missing = client.get(
        f"{URL}/00000000-0000-0000-0000-000000000000", headers=superuser_token_headers
    )

    assert found.status_code == 200 and found.json()["category"] == "admin"
    assert missing.status_code == 404


@pytest.fixture
def actionable_mail(db: Session) -> Generator[MailMessage]:
    message = MailMessage(
        provider_message_id="<actionable@example.com>",
        sender="ana@example.org",
        received_at=get_datetime_utc(),
        category="jobs",
        confidence=0.9,
        summary="Please confirm the interview slot",
        extracted={
            "dates": [
                {
                    "date": "2027-02-01",
                    "kind": "deadline",
                    "label": "Reply by 2027-02-01",
                    "status": "pending",
                    "task_id": None,
                }
            ],
            "tasks": [
                {
                    "text": "test-task: confirm the interview slot",
                    "status": "pending",
                    "task_id": None,
                }
            ],
        },
        llm_status="not_needed",
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    yield message
    db.exec(delete(MailMessage).where(col(MailMessage.id) == message.id))
    db.exec(delete(Task).where(col(Task.title).like("test-task%")))
    db.commit()


def test_add_task_item_to_plan_creates_a_task_and_marks_it_added(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/0",
        headers=superuser_token_headers,
        json={"action": "add_to_plan", "title": "test-task: confirm the slot"},
    )

    assert response.status_code == 200
    item = response.json()["extracted"]["tasks"][0]
    assert item["status"] == "added"
    assert item["task_id"] is not None


def test_add_date_item_to_plan_creates_a_dated_task(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/dates/0",
        headers=superuser_token_headers,
        json={
            "action": "add_to_plan",
            "title": "test-task: reply by the deadline",
            "due_date": "2027-02-01",
        },
    )

    assert response.status_code == 200
    item = response.json()["extracted"]["dates"][0]
    assert item["status"] == "added"
    assert item["task_id"] is not None


def test_added_task_links_back_to_its_mail_and_completing_it_marks_the_mail_handled(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
    db: Session,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/dates/0",
        headers=superuser_token_headers,
        json={
            "action": "add_to_plan",
            "title": "test-task: reply by the deadline",
            "due_date": "2027-02-01",
        },
    )
    item = response.json()["extracted"]["dates"][0]
    assert item["task_due_date"] == "2027-02-01"

    task = db.get(Task, item["task_id"])
    assert task is not None
    assert str(task.source_mail_id) == str(actionable_mail.id)

    complete = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"is_completed": True},
    )
    assert complete.status_code == 200

    db.refresh(actionable_mail)
    assert actionable_mail.handled_at is not None


def test_dismissing_an_item_needs_no_title(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/0",
        headers=superuser_token_headers,
        json={"action": "dismiss"},
    )

    assert response.status_code == 200
    assert response.json()["extracted"]["tasks"][0]["status"] == "dismissed"


def test_an_already_resolved_item_cannot_be_resolved_again(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/0",
        headers=superuser_token_headers,
        json={"action": "dismiss"},
    )

    again = client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/0",
        headers=superuser_token_headers,
        json={"action": "dismiss"},
    )

    assert again.status_code == 409


def test_an_out_of_range_item_is_a_404(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/5",
        headers=superuser_token_headers,
        json={"action": "dismiss"},
    )

    assert response.status_code == 404


def test_add_to_plan_without_a_title_is_rejected(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    actionable_mail: MailMessage,
) -> None:
    response = client.post(
        f"{URL}/{actionable_mail.id}/items/tasks/0",
        headers=superuser_token_headers,
        json={"action": "add_to_plan"},
    )

    assert response.status_code == 422


def _payload(
    message_id: str = "<ing@example.com>", **extra: object
) -> dict[str, object]:
    message: dict[str, object] = {
        "provider_message_id": message_id,
        "sender": "ana@example.org",
        "subject": "Opportunity: a quick call?",
        "received_at": get_datetime_utc().isoformat(),
        "category": "jobs",
        "confidence": 0.85,
        "summary": "Recruiter asks for a call",
        "dates": [
            {"date": "2027-01-20", "kind": "event", "label": "Call on 2027-01-20"}
        ],
        "tasks": [],
        "llm_status": "done",
    }
    message.update(extra)
    return {"messages": [message]}


def test_ingest_without_the_worker_token_is_rejected(client: TestClient) -> None:
    response = client.post(f"{URL}/ingest", json=_payload())

    assert response.status_code == 403


def test_ingest_with_a_user_token_is_still_rejected(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")

    response = client.post(
        f"{URL}/ingest", json=_payload(), headers=superuser_token_headers
    )

    assert response.status_code == 403


@pytest.mark.usefixtures("pat_live")
def test_ingest_stores_the_batch_in_a_worker_run(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    db.commit()

    response = client.post(
        f"{URL}/ingest", json=_payload(), headers={"X-Worker-Token": "the-real-token"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["trigger"] == "worker"
    assert response.json()["output"]["stored"] == 1


@pytest.mark.parametrize(
    "extra",
    [{"category": "urgent"}, {"summary": "x" * 400}, {"body": "full text"}],
)
def test_ingest_rejects_off_contract_items(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, extra: dict[str, object]
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")

    response = client.post(
        f"{URL}/ingest",
        json=_payload(**extra),
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 422


def test_ingest_while_paused_answers_423(
    client: TestClient, db: Session, pat_live: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    pat_live.status = "paused"
    db.add(pat_live)
    db.commit()

    response = client.post(
        f"{URL}/ingest",
        json=_payload("<p@x>"),
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 423


def test_known_mail_returns_only_stored_ids(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mailbox: list[MailMessage]
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")

    response = client.post(
        f"{URL}/known",
        json={"provider_message_ids": [mailbox[0].provider_message_id, "<new@x>"]},
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.json() == {"known_ids": [mailbox[0].provider_message_id]}


def test_worker_endpoints_require_the_worker_token(client: TestClient) -> None:
    base = f"{settings.API_V1_STR}/agents/pat"

    assert (
        client.post(f"{URL}/known", json={"provider_message_ids": []}).status_code
        == 403
    )
    assert client.get(f"{base}/worker-config").status_code == 403


def test_worker_config_returns_the_important_senders(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    agent.config = {**agent.config, "important_senders": [" Ana@Example.org "]}
    db.add(agent)
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/agents/pat/worker-config",
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.json() == {"important_senders": ["ana@example.org"]}
    agent.config = {**agent.config, "important_senders": []}
    db.add(agent)
    db.commit()


def test_ingest_past_the_daily_cap_is_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.agents.pat import routes

    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    monkeypatch.setattr(routes, "MAX_DAILY_INGEST", 0)

    response = client.post(
        f"{URL}/ingest",
        json=_payload("<cap@x>"),
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 429


def test_known_mail_rejects_oversized_ids(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")

    response = client.post(
        f"{URL}/known",
        json={"provider_message_ids": ["x" * 300]},
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 422
