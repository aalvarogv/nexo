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

from pydantic import BaseModel, Field, ValidationError
from sqlmodel import Session, col, select

from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import (
    register_action_executor,
    register_resolution_hook,
)
from app.agents.core.llm import enqueue_llm_job, register_llm_job_handler
from app.agents.core.rules import APPROVAL_LEVEL, propose_action
from app.agents.models import (
    Agent,
    AgentRun,
    Approval,
    LlmJob,
    MailMessage,
    ProposedAction,
)
from app.agents.pat import classify
from app.agents.pat.provider import MockMailProvider
from app.core.config import settings
from app.models import get_datetime_utc

DRAFT_REPLY = "draft_reply"
# The on-request LLM job's purpose (app.agents.core.llm), distinct from
# DRAFT_REPLY above, which is the rules-engine *action* a produced draft
# is then proposed as — this is one step earlier, the drafting itself.
REQUEST_DRAFT_REPLY = "pat_draft_reply_request"
# Mirrors MailMessage.draft_status's own vocabulary (models.py): set while
# the LLM job runs, between the "Draft a reply" click and a result.
DRAFTING = "drafting"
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


def propose_draft(
    session: Session, agent: Agent, run: AgentRun, row: MailMessage, text: str
) -> None:
    """Level 3: the rules engine opens an approval; nothing is written to
    Gmail until the owner approves it. The summary names the recipient
    and category only — never the draft text, which reaches notifications.
    Moved here from app.agents.pat.agent so the on-request handler below
    (same module, same "who owns a draft's lifecycle" reasoning as
    approved_drafts/finish_draft) can call it without a circular import."""
    if agent.autonomy.get(DRAFT_REPLY) != APPROVAL_LEVEL:
        # Drafts only ever go through an approval: at any other level the
        # text would be stored in a proposed action with nothing to wipe
        # it (ADR 0015), so no draft is proposed at all.
        row.draft_status = None
        session.add(row)
        session.commit()
        return
    gate = propose_action(
        session,
        agent,
        run,
        DRAFT_REPLY,
        f"Draft a reply to {row.sender} ({row.category})",
        payload={"mail_message_id": str(row.id), "draft_body": text},
    )
    approval = gate.proposed_action.approval
    if approval is None:  # unreachable at level 3; never keep the text
        gate.proposed_action.payload = None
        session.add(gate.proposed_action)
        session.commit()
        return
    row.draft_status = "pending"
    row.draft_approval_id = approval.id
    session.add(row)
    session.commit()


class DraftReplyResult(BaseModel):
    reply: str = Field(max_length=classify.DRAFT_MAX_CHARS)


def can_request_draft(message: MailMessage) -> bool:
    """Gates the "Draft a reply" button: never for promotions, and never
    while one is already in flight or waiting for a decision."""
    return message.category != "promotions" and message.draft_status not in (
        DRAFTING,
        "pending",
        "approved",
    )


class DraftRequestPreconditionError(ActionPreconditionError):
    pass


def request_draft_reply(
    session: Session,
    agent: Agent,
    run: AgentRun,
    *,
    message: MailMessage,
    instruction: str,
) -> LlmJob:
    """Queues the on-request draft as a private LLM job (local worker
    only, ADR 0010) grounded in the stored summary — see
    classify.build_summary_draft_prompt for why not the full body."""
    if not can_request_draft(message):
        raise DraftRequestPreconditionError(
            f"can't draft a reply: the mail is '{message.draft_status or 'promotions'}'"
        )
    prompt = classify.build_summary_draft_prompt(
        message.sender,
        message.subject or "",
        message.summary,
        message.category,
        instruction,
    )
    job = enqueue_llm_job(
        session,
        agent,
        run,
        prompt,
        DraftReplyResult,
        purpose=REQUEST_DRAFT_REPLY,
        context={"mail_message_id": str(message.id)},
    )
    message.draft_status = DRAFTING
    session.add(message)
    session.commit()
    return job


@register_llm_job_handler(REQUEST_DRAFT_REPLY)
def _apply_draft_reply_request(session: Session, job: LlmJob) -> None:
    mail_message_id = (job.context or {}).get("mail_message_id")
    if not mail_message_id:
        return
    message = session.get(MailMessage, uuid.UUID(mail_message_id))
    # Only act while still "drafting": a purged mail, or one whose request
    # was somehow superseded, must not have an approval sprung on it later.
    if message is None or message.draft_status != DRAFTING:
        return
    reply = _validated_reply(job.result)
    if reply is None:
        # Non-silent failure (no raw error leaks to the owner): the UI
        # shows "Couldn't draft a reply" and re-offers the button.
        message.draft_status = "failed"
        session.add(message)
        session.commit()
        return
    agent = session.get(Agent, job.agent_id)
    run = session.get(AgentRun, job.run_id)
    if agent is None or run is None:
        return
    propose_draft(session, agent, run, message, reply)


def _validated_reply(result: dict[str, Any] | None) -> str | None:
    if result is None:
        return None
    try:
        draft = DraftReplyResult.model_validate(result)
    except ValidationError:
        return None
    return classify.strip_links(draft.reply.strip()) or None
