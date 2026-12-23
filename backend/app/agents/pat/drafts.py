"""Pat's draft replies (Block 7b): proposed at level 3, approved by the
owner in the approvals inbox, written to Gmail's Drafts by the local
worker. Pat never sends anything (docs/agents/pat.md, ADR 0015).

Where the draft text lives, and for how long:
1. Pending: only in the approval's payload (`draft_body`).
2. Approved: the executor copies it to `mail_message.draft_body` (the
   worker's outbox) and the resolution hook wipes it from the approval.
   In mock mode there is no worker, so the mock "saves" it at once.
3. Saved / failed / rejected / expired: wiped everywhere.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import (
    register_action_executor,
    register_resolution_hook,
)
from app.agents.models import Agent, AgentRun, Approval, MailMessage, ProposedAction
from app.agents.pat import classify
from app.agents.pat.provider import MockMailProvider
from app.core.config import settings
from app.models import get_datetime_utc

DRAFT_REPLY = "draft_reply"
# An approved draft the worker hasn't written within this window is given
# up on (and its text wiped): the worker is probably not running.
APPROVED_DRAFT_TTL_DAYS = 7
_WIPED = "[removed once the approval was resolved]"


class DraftReplyPayload(BaseModel):
    mail_message_id: uuid.UUID = Field(json_schema_extra={"readOnly": True})
    draft_body: str = Field(
        min_length=1,
        max_length=classify.DRAFT_MAX_CHARS,
        title="Draft",
        description="The reply saved to Gmail's Drafts. It is never sent.",
    )


class DraftPreconditionError(ActionPreconditionError):
    pass


_mock_provider = MockMailProvider()


@register_action_executor(DRAFT_REPLY, payload_model=DraftReplyPayload)
def _execute_draft_reply(
    session: Session, _agent: Agent, _run: AgentRun, proposed_action: ProposedAction
) -> None:
    """Re-checks that the mail still exists (retention may have purged it)
    and still has this draft pending. Doesn't commit."""
    payload = DraftReplyPayload.model_validate(proposed_action.payload or {})
    message = session.get(MailMessage, payload.mail_message_id)
    if message is None:
        raise DraftPreconditionError("the e-mail was deleted by the retention policy")
    if message.draft_status != "pending":
        raise DraftPreconditionError(
            f"the draft is '{message.draft_status}', not pending"
        )
    message.draft_approved_at = get_datetime_utc()
    if settings.PAT_MAIL_SOURCE == "mock":
        _mock_provider.save_draft(message.provider_message_id, payload.draft_body)
        message.draft_status, message.draft_body = "saved", None
    else:
        message.draft_status, message.draft_body = "approved", payload.draft_body
    session.add(message)


def _wipe(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if payload is None or "draft_body" not in payload:
        return payload
    return {**payload, "draft_body": _WIPED}


@register_resolution_hook(DRAFT_REPLY)
def _on_draft_resolved(
    session: Session, proposed_action: ProposedAction, approval: Approval
) -> None:
    """Whatever the outcome, the draft text leaves the approval: the inbox
    only holds it while pending (ADR 0015)."""
    approval.original_payload = _wipe(approval.original_payload)
    approval.edited_payload = _wipe(approval.edited_payload)
    proposed_action.payload = _wipe(proposed_action.payload)
    message = session.exec(
        select(MailMessage).where(col(MailMessage.draft_approval_id) == approval.id)
    ).first()
    if message is not None and approval.status in ("rejected", "expired", "failed"):
        message.draft_status, message.draft_body = approval.status, None
        session.add(message)


def approved_drafts(session: Session) -> list[MailMessage]:
    return list(
        session.exec(
            select(MailMessage)
            .where(col(MailMessage.draft_status) == "approved")
            .order_by(col(MailMessage.draft_approved_at))
        ).all()
    )


def finish_draft(session: Session, message: MailMessage, status: str) -> None:
    message.draft_status, message.draft_body = status, None
    session.add(message)
    session.commit()


def expire_stale_approved_drafts(session: Session, now: datetime) -> int:
    cutoff = now - timedelta(days=APPROVED_DRAFT_TTL_DAYS)
    stale = session.exec(
        select(MailMessage).where(
            col(MailMessage.draft_status) == "approved",
            col(MailMessage.draft_approved_at) < cutoff,
        )
    ).all()
    for message in stale:
        message.draft_status, message.draft_body = "failed", None
        session.add(message)
    session.commit()
    return len(stale)
