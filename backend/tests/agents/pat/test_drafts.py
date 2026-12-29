from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, select

from app.agents.core.approvals import (
    ApprovalExecutionFailedError,
    decide_approval,
    expire_pending_approvals,
)
from app.agents.core.llm import complete_llm_job
from app.agents.core.runner import run_agent
from app.agents.models import Agent, AgentRun, Approval, MailMessage, ProposedAction
from app.agents.pat import drafts
from app.core.config import settings
from app.models import get_datetime_utc

TOKEN = {"X-Worker-Token": "the-real-token"}


@pytest.fixture
def pat(db: Session) -> Generator[Agent]:
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    agent.status, agent.mode = "idle", "live"
    db.add(agent)
    db.commit()
    db.refresh(agent)
    drafts._mock_provider.saved_drafts.clear()
    yield agent
    agent.status, agent.mode = "idle", "dry_run"
    db.add(agent)
    db.commit()


def _drafted(db: Session) -> list[MailMessage]:
    db.expire_all()
    return list(
        db.exec(select(MailMessage).where(col(MailMessage.draft_status).is_not(None)))
    )


def _storable_message(db: Session) -> MailMessage:
    """Any stored mail eligible for a draft request (not promotions)."""
    message = db.exec(
        select(MailMessage).where(col(MailMessage.category) != "promotions")
    ).first()
    assert message is not None
    return message


def _request_and_complete_draft(
    db: Session,
    pat: Agent,
    message: MailMessage,
    *,
    reply: str = "Thanks, I'll get back to you.",
    instruction: str = "",
) -> MailMessage:
    """Drives the on-request flow end to end: queues the LLM job (as
    Inbox's "Draft a reply" button would) and completes it as the local
    worker would, which runs the registered handler synchronously."""
    run = AgentRun(agent_id=pat.id, trigger="manual", status="succeeded")
    db.add(run)
    db.commit()
    db.refresh(run)
    job = drafts.request_draft_reply(
        db, pat, run, message=message, instruction=instruction
    )
    complete_llm_job(db, job, result={"reply": reply})
    db.refresh(message)
    return message


def _approval_parts(
    db: Session, message: MailMessage
) -> tuple[Approval, ProposedAction, Agent, AgentRun]:
    approval = db.get(Approval, message.draft_approval_id)
    assert approval is not None
    action = db.get(ProposedAction, approval.proposed_action_id)
    assert action is not None
    run = db.get(AgentRun, action.run_id)
    assert run is not None
    agent = db.get(Agent, run.agent_id)
    assert agent is not None
    return approval, action, agent, run


def _decide(
    db: Session, message: MailMessage, decision: str, edited: dict | None = None
) -> Approval:
    approval, action, agent, run = _approval_parts(db, message)
    return decide_approval(
        db, approval, action, agent, run, decision=decision, edited_payload=edited
    )


def _assert_text_wiped(db: Session, approval_id: object) -> None:
    db.expire_all()
    approval = db.get(Approval, approval_id)
    assert approval is not None
    action = db.get(ProposedAction, approval.proposed_action_id)
    assert action is not None
    for payload in (approval.original_payload, approval.edited_payload, action.payload):
        if payload is not None:
            assert payload["draft_body"] == drafts._WIPED


def test_running_pat_never_drafts_anything_on_its_own(db: Session, pat: Agent) -> None:
    """Drafting is on request only now (Inbox's "Draft a reply" button) —
    a run that only fetches and stores mail must never propose one."""
    run_agent(db, pat, trigger="manual")

    assert _drafted(db) == []


def test_requesting_a_draft_proposes_it_for_approval_when_live(
    db: Session, pat: Agent
) -> None:
    run_agent(db, pat, trigger="manual")
    message = _storable_message(db)

    message = _request_and_complete_draft(db, pat, message)

    assert message.draft_status == "pending"
    assert message.draft_body is None  # pending text: approval only
    approval, action, _, _ = _approval_parts(db, message)
    assert approval.status == "pending"
    assert action.payload is not None
    assert action.payload["draft_body"] == "Thanks, I'll get back to you."


def test_no_draft_is_proposed_unless_drafts_need_approval(
    db: Session, pat: Agent
) -> None:
    run_agent(db, pat, trigger="manual")
    message = _storable_message(db)
    pat.autonomy = {**pat.autonomy, "draft_reply": 1}
    db.add(pat)
    db.commit()

    try:
        run = AgentRun(agent_id=pat.id, trigger="manual", status="succeeded")
        db.add(run)
        db.commit()
        db.refresh(run)
        job = drafts.request_draft_reply(db, pat, run, message=message, instruction="")

        complete_llm_job(db, job, result={"reply": "Thanks, I'll get back to you."})

        db.refresh(message)
        assert message.draft_status is None
        actions = db.exec(
            select(ProposedAction).where(ProposedAction.run_id == run.id)
        ).all()
        assert actions == []
    finally:
        pat.autonomy = {**pat.autonomy, "draft_reply": 3}
        db.add(pat)
        db.commit()


def test_a_failed_draft_job_leaves_the_mail_failed_not_silently_stuck(
    db: Session, pat: Agent
) -> None:
    run_agent(db, pat, trigger="manual")
    message = _storable_message(db)
    run = AgentRun(agent_id=pat.id, trigger="manual", status="succeeded")
    db.add(run)
    db.commit()
    db.refresh(run)
    job = drafts.request_draft_reply(db, pat, run, message=message, instruction="")

    complete_llm_job(db, job, error="local model timed out")

    db.refresh(message)
    assert message.draft_status == "failed"


def test_cannot_request_a_draft_for_promotions_or_while_one_is_in_flight(
    db: Session, pat: Agent
) -> None:
    run_agent(db, pat, trigger="manual")
    promo = db.exec(
        select(MailMessage).where(col(MailMessage.category) == "promotions")
    ).first()
    assert promo is not None
    assert drafts.can_request_draft(promo) is False

    other = _storable_message(db)
    assert drafts.can_request_draft(other) is True
    other = _request_and_complete_draft(db, pat, other)
    assert drafts.can_request_draft(other) is False  # now "pending"


def test_routing_is_stored_as_data_from_the_category(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")

    rows = db.exec(select(MailMessage)).all()
    by_category = {m.category: m.routed_to for m in rows}
    assert by_category["jobs"] == "florentino"
    assert by_category["scheduling"] == "casio"
    assert by_category["travel"] == "casio"
    assert by_category["promotions"] is None


def test_approving_in_mock_mode_saves_the_draft_and_wipes_its_text(
    db: Session, pat: Agent
) -> None:
    run_agent(db, pat, trigger="manual")
    message = _request_and_complete_draft(db, pat, _storable_message(db))

    approval = _decide(db, message, "approved")

    db.refresh(message)
    assert approval.status == "approved"
    assert message.draft_status == "saved" and message.draft_body is None
    assert drafts._mock_provider.saved_drafts[0][0] == message.provider_message_id
    _assert_text_wiped(db, approval.id)


def test_an_edited_draft_is_what_gets_saved(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _request_and_complete_draft(db, pat, _storable_message(db))

    _decide(
        db,
        message,
        "approved",
        {"mail_message_id": str(message.id), "draft_body": "Edited by the owner"},
    )

    assert drafts._mock_provider.saved_drafts == [
        (message.provider_message_id, "Edited by the owner")
    ]


def test_rejecting_saves_nothing_and_wipes_the_text(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _request_and_complete_draft(db, pat, _storable_message(db))

    approval = _decide(db, message, "rejected")

    db.refresh(message)
    assert message.draft_status == "rejected"
    assert drafts._mock_provider.saved_drafts == []
    _assert_text_wiped(db, approval.id)


def test_an_expired_draft_is_wiped(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _request_and_complete_draft(db, pat, _storable_message(db))

    expire_pending_approvals(db, now=get_datetime_utc() + timedelta(days=2))

    db.refresh(message)
    assert message.draft_status == "expired"
    _assert_text_wiped(db, message.draft_approval_id)


def test_a_draft_for_purged_mail_fails_and_is_wiped(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _request_and_complete_draft(db, pat, _storable_message(db))
    approval_id = message.draft_approval_id
    approval, action, agent, run = _approval_parts(db, message)
    db.delete(message)
    db.commit()

    with pytest.raises(ApprovalExecutionFailedError):
        decide_approval(db, approval, action, agent, run, decision="approved")

    _assert_text_wiped(db, approval_id)


def test_worker_mode_hands_approved_drafts_to_the_worker_once(
    client: TestClient,
    db: Session,
    pat: Agent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_agent(db, pat, trigger="manual")
    monkeypatch.setattr(settings, "PAT_MAIL_SOURCE", "worker")
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")
    message = _request_and_complete_draft(db, pat, _storable_message(db))
    approval = _decide(db, message, "approved")
    base = f"{settings.API_V1_STR}/agents/pat/drafts"

    outbox = client.get(f"{base}/approved", headers=TOKEN).json()
    saved = client.post(
        f"{base}/{message.id}/outcome", json={"saved": True}, headers=TOKEN
    )
    again = client.post(
        f"{base}/{message.id}/outcome", json={"saved": True}, headers=TOKEN
    )

    assert [d["mail_message_id"] for d in outbox] == [str(message.id)]
    assert outbox[0]["draft_body"]
    assert saved.status_code == 204 and again.status_code == 409
    db.refresh(message)
    assert message.draft_status == "saved" and message.draft_body is None
    _assert_text_wiped(db, approval.id)


def test_draft_outbox_requires_the_worker_token(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/agents/pat/drafts/approved")

    assert response.status_code == 403


def test_approved_drafts_the_worker_never_wrote_are_given_up(
    db: Session, pat: Agent
) -> None:
    message = MailMessage(
        provider_message_id="<stale@example.com>",
        sender="a@example.com",
        received_at=get_datetime_utc(),
        category="important",
        confidence=0.9,
        summary="x",
        llm_status="not_needed",
        draft_status="approved",
        draft_body="Old text",
        draft_approved_at=get_datetime_utc() - timedelta(days=8),
    )
    db.add(message)
    db.commit()

    run_agent(db, pat, trigger="manual")

    db.refresh(message)
    assert message.draft_status == "failed" and message.draft_body is None


def test_pat_has_no_send_action_at_any_level(db: Session) -> None:
    agent = db.exec(select(Agent).where(Agent.slug == "pat")).one()

    assert agent.autonomy == {"fetch_new_mail": 0, "store_mail": 1, "draft_reply": 3}
