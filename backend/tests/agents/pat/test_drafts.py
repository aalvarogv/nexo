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


def test_a_live_run_proposes_drafts_only_for_personal_questions(
    db: Session, pat: Agent
) -> None:
    run = run_agent(db, pat, trigger="manual")

    drafted = _drafted(db)
    assert run.output is not None and run.output["drafts_proposed"] == len(drafted) == 2
    assert all(m.draft_status == "pending" for m in drafted)
    assert all(m.draft_body is None for m in drafted)  # pending text: approval only
    approval, action, _, _ = _approval_parts(db, drafted[0])
    assert approval.status == "pending"
    assert action.payload is not None and action.payload["draft_body"]
    assert (
        "Thanks" in action.payload["draft_body"]
        or "Gracias" in action.payload["draft_body"]
    )


def test_dry_run_proposes_no_drafts(db: Session, pat: Agent) -> None:
    pat.mode = "dry_run"
    db.add(pat)
    db.commit()

    run_agent(db, pat, trigger="manual")

    assert _drafted(db) == []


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
    message = _drafted(db)[0]

    approval = _decide(db, message, "approved")

    db.refresh(message)
    assert approval.status == "approved"
    assert message.draft_status == "saved" and message.draft_body is None
    assert drafts._mock_provider.saved_drafts[0][0] == message.provider_message_id
    _assert_text_wiped(db, approval.id)


def test_an_edited_draft_is_what_gets_saved(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _drafted(db)[0]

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
    message = _drafted(db)[0]

    approval = _decide(db, message, "rejected")

    db.refresh(message)
    assert message.draft_status == "rejected"
    assert drafts._mock_provider.saved_drafts == []
    _assert_text_wiped(db, approval.id)


def test_an_expired_draft_is_wiped(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _drafted(db)[0]

    expire_pending_approvals(db, now=get_datetime_utc() + timedelta(days=2))

    db.refresh(message)
    assert message.draft_status == "expired"
    _assert_text_wiped(db, message.draft_approval_id)


def test_a_draft_for_purged_mail_fails_and_is_wiped(db: Session, pat: Agent) -> None:
    run_agent(db, pat, trigger="manual")
    message = _drafted(db)[0]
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
    message = _drafted(db)[0]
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


def test_no_draft_is_proposed_unless_drafts_need_approval(
    db: Session, pat: Agent
) -> None:
    pat.autonomy = {**pat.autonomy, "draft_reply": 1}
    db.add(pat)
    db.commit()

    try:
        run = run_agent(db, pat, trigger="manual")

        actions = db.exec(
            select(ProposedAction).where(
                ProposedAction.run_id == run.id,
                ProposedAction.action_type == "draft_reply",
            )
        ).all()
        assert actions == []
        assert _drafted(db) == []
    finally:
        pat.autonomy = {**pat.autonomy, "draft_reply": 3}
        db.add(pat)
        db.commit()
