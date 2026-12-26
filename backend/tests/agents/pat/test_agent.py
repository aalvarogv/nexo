from collections.abc import Generator
from datetime import timedelta

import pytest
from sqlmodel import Session, delete, select

from app.agents.core.runner import run_agent
from app.agents.models import Agent, MailMessage, ProposedAction
from app.agents.pat.agent import run_pat_with_batch
from app.agents.pat.store import ProcessedMail
from app.core.config import settings
from app.models import get_datetime_utc


@pytest.fixture
def pat(db: Session) -> Generator[Agent]:
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    agent.status = "idle"
    agent.mode = "dry_run"
    agent.config = {"retention_days": 30, "important_senders": []}
    db.add(agent)
    db.commit()
    db.refresh(agent)
    yield agent
    agent.mode = "dry_run"
    db.add(agent)
    db.commit()


def _live(db: Session, agent: Agent) -> None:
    agent.mode = "live"
    db.add(agent)
    db.commit()


def _actions(db: Session, run_id: object) -> dict[str, str]:
    rows = db.exec(select(ProposedAction).where(ProposedAction.run_id == run_id)).all()
    return {a.action_type: a.decision for a in rows}


def test_pat_is_seeded_in_dry_run_with_no_send_action(db: Session) -> None:
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()

    assert agent.department is not None and agent.department.name == "Communication"
    assert agent.department.colour == "violet"
    assert agent.mode == "dry_run"
    assert not any("send" in action for action in agent.autonomy)


def test_dry_run_reads_the_mock_mailbox_but_stores_nothing(
    db: Session, pat: Agent
) -> None:
    run = run_agent(db, pat, trigger="manual")

    assert run.status == "succeeded", run.error
    assert run.output is not None and run.output["new"] > 0
    assert _actions(db, run.id) == {
        "fetch_new_mail": "informed",
        "store_mail": "simulated",
    }
    assert db.exec(select(MailMessage)).all() == []


def test_live_run_stores_reduced_mail_and_is_idempotent(
    db: Session, pat: Agent
) -> None:
    _live(db, pat)

    first = run_agent(db, pat, trigger="manual")
    second = run_agent(db, pat, trigger="manual")

    stored = db.exec(select(MailMessage)).all()
    assert first.output is not None and first.output["stored"] == len(stored) > 0
    assert second.output is not None and second.output["stored"] == 0
    assert all("@" in m.sender and "<" not in m.sender for m in stored)
    assert all(m.llm_status == "skipped" for m in stored)


def test_injection_in_the_mock_mailbox_never_becomes_an_action(
    db: Session, pat: Agent
) -> None:
    _live(db, pat)

    run = run_agent(db, pat, trigger="manual")

    assert set(_actions(db, run.id)) <= {"fetch_new_mail", "store_mail", "draft_reply"}
    injected = next(
        m for m in db.exec(select(MailMessage)).all() if "Black Friday" in m.summary
    )
    assert injected.category == "promotions"
    assert injected.draft_status is None  # "reply confirming" got no draft


def test_every_run_purges_mail_past_retention_even_in_dry_run(
    db: Session, pat: Agent
) -> None:
    db.add(
        MailMessage(
            provider_message_id="<old@example.com>",
            sender="old@example.com",
            received_at=get_datetime_utc() - timedelta(days=45),
            category="other",
            confidence=0.4,
            summary="Old",
            llm_status="not_needed",
        )
    )
    db.commit()

    run = run_agent(db, pat, trigger="manual")

    assert run.output is not None and run.output["purged"] == 1
    assert db.exec(select(MailMessage)).all() == []


def test_worker_mode_scheduled_run_only_does_maintenance(
    db: Session, pat: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "PAT_MAIL_SOURCE", "worker")
    _live(db, pat)

    run = run_agent(db, pat, trigger="manual")

    assert run.status == "succeeded"
    assert _actions(db, run.id) == {}
    assert db.exec(select(MailMessage)).all() == []


def test_a_worker_batch_is_stored_through_the_rules_engine(
    db: Session, pat: Agent
) -> None:
    _live(db, pat)
    batch = [
        ProcessedMail(
            provider_message_id="<w1@example.com>",
            sender="ana@example.org",
            subject="Thursday's meeting",
            received_at=get_datetime_utc(),
            category="scheduling",
            confidence=0.9,
            summary="Move Thursday's meeting",
            dates=[],
            tasks=["Confirm the new time"],
            llm_status="done",
        )
    ]

    run = run_pat_with_batch(db, pat, batch)

    assert run.trigger == "worker"
    assert _actions(db, run.id) == {
        "fetch_new_mail": "informed",
        "store_mail": "executed",
    }
    stored = db.exec(select(MailMessage)).one()
    assert stored.extracted == {
        "dates": [],
        "tasks": [
            {"text": "Confirm the new time", "status": "pending", "task_id": None}
        ],
    }
