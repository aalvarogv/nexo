"""Pat's own endpoints: reading classified mail (owner) and ingesting the
local worker's analysed batches (worker token). See docs/agents/pat.md."""

import uuid
from datetime import date, timedelta
from typing import Annotated, Any, get_args

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlmodel import col, func, select

from app.agents.core.runner import (
    AgentAlreadyRunningError,
    AgentPausedError,
)
from app.agents.models import (
    Agent,
    AgentRun,
    AgentRunPublic,
    MailMessage,
    MailMessagePublic,
    MailMessagesPublic,
    MailStatsPublic,
)
from app.agents.pat.agent import run_pat_with_batch
from app.agents.pat.drafts import (
    DraftRequestPreconditionError,
    approved_drafts,
    finish_draft,
    request_draft_reply,
)
from app.agents.pat.store import (
    MAX_DAILY_INGEST,
    MAX_INGEST_BATCH,
    Category,
    ExtractedItemAlreadyResolvedError,
    ExtractedItemNotFoundError,
    ItemAction,
    ItemGroup,
    MailIngestBatch,
    PromotionsDigestEntry,
    build_mail_stats,
    important_senders_for,
    promotions_digest,
    resolve_extracted_item,
    stored_in_last_day,
    vip_unhandled_mail,
)
from app.api.deps import CurrentUser, SessionDep, WorkerTokenDep
from app.models import get_datetime_utc

router = APIRouter(prefix="/agents/pat", tags=["agents"])

_CATEGORIES = get_args(Category)


@router.get("/mail", response_model=MailMessagesPublic)
def read_mail(
    session: SessionDep,
    _current_user: CurrentUser,
    category: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    if category is not None and category not in _CATEGORIES:
        raise HTTPException(status_code=422, detail="Unknown category")
    filters = [col(MailMessage.category) == category] if category else []
    count = session.exec(
        select(func.count()).select_from(MailMessage).where(*filters)
    ).one()
    rows = session.exec(
        select(MailMessage)
        .where(*filters)
        .order_by(col(MailMessage.received_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    data = [MailMessagePublic.model_validate(r) for r in rows]
    return MailMessagesPublic(data=data, count=count)


@router.get("/mail/stats", response_model=MailStatsPublic)
def read_mail_stats(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Grouped counts for the Inbox screen's filter chips and subtext —
    placed before /mail/{mail_id} so "stats" isn't read as an id."""
    agent = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    return build_mail_stats(session, agent)


@router.get("/mail/vip-unhandled", response_model=list[MailMessagePublic])
def read_vip_unhandled_mail(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Today's "Needs you" strip: unhandled mail from a VIP sender,
    without waiting on a notification — placed before /mail/{mail_id} so
    "vip-unhandled" isn't read as an id."""
    agent = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Pat agent not configured")
    return vip_unhandled_mail(session, agent)


@router.get("/mail/promotions-digest", response_model=list[PromotionsDigestEntry])
def read_promotions_digest(session: SessionDep, _current_user: CurrentUser) -> Any:
    """The weekly Promotions clean-up card: volume and opens per sender
    over the last 7 days — placed before /mail/{mail_id} for the same
    reason as vip-unhandled above."""
    since = get_datetime_utc() - timedelta(days=7)
    return promotions_digest(session, since=since)


@router.get("/mail/{mail_id}", response_model=MailMessagePublic)
def read_mail_message(
    session: SessionDep, _current_user: CurrentUser, mail_id: uuid.UUID
) -> Any:
    message = session.get(MailMessage, mail_id)
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.opened_at is None:
        message.opened_at = get_datetime_utc()
        session.add(message)
        session.commit()
        session.refresh(message)
    return message


class DraftReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instruction: Annotated[str, StringConstraints(max_length=500)] = ""


@router.post("/mail/{mail_id}/draft-reply", response_model=MailMessagePublic)
def request_mail_draft_reply(
    session: SessionDep,
    _current_user: CurrentUser,
    mail_id: uuid.UUID,
    body: DraftReplyRequest,
) -> Any:
    """The Inbox "Draft a reply" button: queues a local-only LLM job
    (ADR 0010) drafted from the stored summary, since the full body never
    reaches here (ADR 0015) — see app.agents.pat.classify.
    build_summary_draft_prompt."""
    message = session.get(MailMessage, mail_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    agent = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Pat agent not configured")
    run = AgentRun(agent_id=agent.id, trigger="manual", status="succeeded")
    session.add(run)
    session.commit()
    session.refresh(run)
    try:
        request_draft_reply(
            session, agent, run, message=message, instruction=body.instruction
        )
    except DraftRequestPreconditionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.refresh(message)
    return message


class ExtractedItemAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: ItemAction
    # Required (and only meaningful) for "add_to_plan"; pre-filled by the
    # frontend from the item's own text/label, editable before confirming.
    title: Annotated[str, StringConstraints(min_length=1, max_length=255)] | None = None
    due_date: date | None = None


@router.post("/mail/{mail_id}/items/{group}/{index}", response_model=MailMessagePublic)
def act_on_extracted_item(
    session: SessionDep,
    current_user: CurrentUser,
    mail_id: uuid.UUID,
    group: ItemGroup,
    index: int,
    body: ExtractedItemAction,
) -> Any:
    """ "Add to Plan" or "Dismiss" one task or date Pat extracted — every
    item the Inbox shows is actionable, never a dead button
    (docs/agents/pat.md "Actions and autonomy")."""
    message = session.get(MailMessage, mail_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    if body.action == "add_to_plan" and not body.title:
        raise HTTPException(status_code=422, detail="title is required to add to Plan")
    try:
        return resolve_extracted_item(
            session,
            message,
            group=group,
            index=index,
            action=body.action,
            owner_id=current_user.id,
            title=body.title,
            due_date=body.due_date,
        )
    except ExtractedItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ExtractedItemAlreadyResolvedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/mail/ingest", response_model=AgentRunPublic)
def ingest_mail(
    session: SessionDep, _worker_token: WorkerTokenDep, batch: MailIngestBatch
) -> Any:
    """Called by the local mail worker (`worker/pat_mail_worker.py`) with
    mail it has already analysed on the owner's machine — reduced fields
    only, never a body (ADR 0015). Starts a normal Pat run that stores the
    batch through the rules engine, so dry-run and autonomy still apply.
    A busy or paused Pat answers 409/423 and the worker retries later.
    """
    agent = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Pat agent not configured")
    now = get_datetime_utc()
    if stored_in_last_day(session, now) + len(batch.messages) > MAX_DAILY_INGEST:
        raise HTTPException(status_code=429, detail="Daily ingest limit reached")
    try:
        return run_pat_with_batch(session, agent, batch.messages)
    except AgentPausedError as exc:
        raise HTTPException(status_code=423, detail="Pat is paused") from exc
    except AgentAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail="Pat is already running") from exc


class KnownMailQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_message_ids: list[Annotated[str, StringConstraints(max_length=255)]] = (
        Field(max_length=MAX_INGEST_BATCH)
    )


class KnownMailResult(BaseModel):
    known_ids: list[str]


class PatWorkerConfig(BaseModel):
    important_senders: list[str]


@router.post("/mail/known", response_model=KnownMailResult)
def read_known_mail(
    session: SessionDep, _worker_token: WorkerTokenDep, query: KnownMailQuery
) -> Any:
    """Which of these ids are already stored, so the worker skips them
    before spending local model time on them. Returns ids the worker
    itself sent — nothing new crosses the boundary."""
    if not query.provider_message_ids:
        return KnownMailResult(known_ids=[])
    known = session.exec(
        select(MailMessage.provider_message_id).where(
            col(MailMessage.provider_message_id).in_(query.provider_message_ids)
        )
    ).all()
    return KnownMailResult(known_ids=list(known))


@router.get("/worker-config", response_model=PatWorkerConfig)
def read_worker_config(session: SessionDep, _worker_token: WorkerTokenDep) -> Any:
    """The owner's Pat settings the worker's classification needs."""
    agent = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Pat agent not configured")
    return PatWorkerConfig(important_senders=sorted(important_senders_for(agent)))


class ApprovedDraft(BaseModel):
    mail_message_id: uuid.UUID
    provider_message_id: str
    draft_body: str


class DraftOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    saved: bool


@router.get("/drafts/approved", response_model=list[ApprovedDraft])
def read_approved_drafts(session: SessionDep, _worker_token: WorkerTokenDep) -> Any:
    """The worker's outbox: drafts the owner approved, for it to write to
    Gmail's Drafts folder (it looks the original up by message-id)."""
    return [
        ApprovedDraft(
            mail_message_id=m.id,
            provider_message_id=m.provider_message_id,
            draft_body=m.draft_body or "",
        )
        for m in approved_drafts(session)
        if m.draft_body
    ]


@router.post("/drafts/{mail_id}/outcome", status_code=204)
def report_draft_outcome(
    session: SessionDep,
    _worker_token: WorkerTokenDep,
    mail_id: uuid.UUID,
    outcome: DraftOutcome,
) -> None:
    """Saved or not, the draft text is wiped from the database now."""
    message = session.get(MailMessage, mail_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.draft_status != "approved":
        raise HTTPException(status_code=409, detail="Draft is not waiting to be saved")
    finish_draft(session, message, "saved" if outcome.saved else "failed")
