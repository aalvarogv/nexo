"""Turning analysed mail into stored rows, and deleting them on time.

`ProcessedMail` is the one shape both mail sources produce — the mock
path in-process, the local worker over the ingest endpoint — so the
backend validates and stores worker results exactly like its own. It is
also everything Neon ever holds about an e-mail (ADR 0015).
"""

from datetime import UTC, date, datetime, timedelta
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, col, delete, func, select

from app.agents.models import Agent, MailMessage, MailStatsPublic
from app.agents.pat import classify
from app.agents.pat.provider import RawMailMessage

DEFAULT_RETENTION_DAYS = 30
# Upper bound for one ingest call: a day of mail for one person, with a
# wide margin. A bigger batch is a bug (or abuse), not a busy inbox.
MAX_INGEST_BATCH = 200
# Upper bound on mail stored per rolling 24 hours. A real inbox stays far
# below it; a leaked worker token can't flood the owner's list with fake
# "important" mail past it.
MAX_DAILY_INGEST = 1000

Category = Literal[
    "important", "admin", "promotions", "jobs", "scheduling", "travel", "other"
]
LlmStatus = Literal["not_needed", "done", "failed", "skipped"]


class ProcessedMail(BaseModel):
    # Unknown fields are an error, not ignored: a worker bug that started
    # sending a body or subject must fail loudly, not be silently dropped.
    model_config = ConfigDict(extra="forbid")

    provider_message_id: str = Field(min_length=1, max_length=255)
    sender: str = Field(min_length=1, max_length=255)
    subject: str = Field(max_length=255)
    received_at: datetime
    category: Category
    confidence: float = Field(ge=0, le=1)
    summary: str = Field(max_length=classify.SUMMARY_MAX_CHARS)
    dates: list[date] = Field(default_factory=list, max_length=classify.MAX_DATES)
    tasks: list[str] = Field(default_factory=list, max_length=classify.MAX_TASKS)
    llm_status: LlmStatus
    # Block 7b: a draft reply written on the owner's machine (local model or
    # template). Only ever held by a pending approval once stored.
    draft_reply: str | None = Field(default=None, max_length=classify.DRAFT_MAX_CHARS)

    @field_validator("tasks")
    @classmethod
    def _task_length(cls, tasks: list[str]) -> list[str]:
        return [t[: classify.TASK_MAX_CHARS] for t in tasks]

    @field_validator("received_at")
    @classmethod
    def _not_in_the_future(cls, received_at: datetime) -> datetime:
        # The Date header is sender-controlled: a date in the future would
        # otherwise dodge the retention purge until that date.
        now = datetime.now(UTC)
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
        return min(received_at, now)

    @field_validator("draft_reply")
    @classmethod
    def _no_links_in_drafts(cls, draft: str | None) -> str | None:
        # The worker already strips them; the backend doesn't take its word.
        return classify.strip_links(draft) if draft is not None else None

    @field_validator("summary")
    @classmethod
    def _clean_summary(cls, summary: str) -> str:
        # Same cleaning the worker already applies; repeated here because
        # the backend never trusts what crosses the HTTP boundary.
        return classify.clean_text(summary)

    @field_validator("subject")
    @classmethod
    def _clean_subject(cls, subject: str) -> str:
        return classify.clean_text(subject)


class MailIngestBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[ProcessedMail] = Field(max_length=MAX_INGEST_BATCH)


def process_raw_message(
    raw: RawMailMessage,
    *,
    important_senders: frozenset[str],
    llm_status: LlmStatus,
) -> ProcessedMail:
    analysis = classify.analyse(
        raw.sender, raw.subject, raw.body, raw.received_at, important_senders
    )
    return ProcessedMail(
        provider_message_id=raw.provider_message_id,
        sender=classify.sender_for_storage(raw.sender),
        subject=raw.subject[:255],
        received_at=raw.received_at,
        category=cast(Category, analysis.category),
        confidence=analysis.confidence,
        summary=analysis.summary,
        dates=[date.fromisoformat(d) for d in analysis.dates],
        tasks=analysis.tasks,
        llm_status=llm_status,
        draft_reply=classify.template_reply(raw.body)
        if classify.wants_reply(raw.sender, analysis.category, raw.body, analysis.tasks)
        else None,
    )


def important_senders_for(agent: Agent) -> frozenset[str]:
    senders = agent.config.get("important_senders", [])
    if not isinstance(senders, list):
        return frozenset()
    return frozenset(s.strip().lower() for s in senders if isinstance(s, str))


def new_messages(
    session: Session, messages: list[ProcessedMail]
) -> list[ProcessedMail]:
    """Drops the ones already stored (and duplicates within the batch)."""
    ids = [m.provider_message_id for m in messages]
    if not ids:
        return []
    existing = set(
        session.exec(
            select(MailMessage.provider_message_id).where(
                col(MailMessage.provider_message_id).in_(ids)
            )
        ).all()
    )
    fresh: list[ProcessedMail] = []
    seen: set[str] = set()
    for message in messages:
        if message.provider_message_id in existing | seen:
            continue
        seen.add(message.provider_message_id)
        fresh.append(message)
    return fresh


def store_messages(
    session: Session, messages: list[ProcessedMail]
) -> list[tuple[MailMessage, str | None]]:
    """Caller has already filtered with `new_messages`. Doesn't commit:
    runs inside the rules engine's gated callback, which owns that.
    Returns each stored row with its draft text (never stored on the row
    itself: the draft only lives in a pending approval)."""
    stored: list[tuple[MailMessage, str | None]] = []
    for message in messages:
        row = MailMessage(
            provider_message_id=message.provider_message_id,
            sender=message.sender,
            subject=message.subject or None,
            received_at=message.received_at,
            category=message.category,
            confidence=message.confidence,
            summary=message.summary,
            extracted={
                "dates": [d.isoformat() for d in message.dates],
                "tasks": message.tasks,
            },
            llm_status=message.llm_status,
            # Computed here from the validated category, never taken
            # from the worker.
            routed_to=classify.route_for(message.category),
        )
        session.add(row)
        stored.append((row, message.draft_reply))
    session.flush()
    return stored


def retention_days_for(agent: Agent) -> int:
    value = agent.config.get("retention_days", DEFAULT_RETENTION_DAYS)
    # A misconfigured value must not disable retention: fall back to the
    # default instead of keeping mail forever (or deleting everything).
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        return DEFAULT_RETENTION_DAYS
    return value


def purge_old_mail(session: Session, agent: Agent, now: datetime) -> int:
    cutoff = now - timedelta(days=retention_days_for(agent))
    result = session.exec(
        delete(MailMessage).where(col(MailMessage.received_at) < cutoff)
    )
    session.commit()
    return int(result.rowcount or 0)


def stored_in_last_day(session: Session, now: datetime) -> int:
    return int(
        session.exec(
            select(func.count())
            .select_from(MailMessage)
            .where(col(MailMessage.created_at) >= now - timedelta(days=1))
        ).one()
    )


def build_mail_stats(session: Session) -> MailStatsPublic:
    by_category = dict(
        session.exec(
            select(MailMessage.category, func.count()).group_by(
                col(MailMessage.category)
            )
        ).all()
    )
    total = sum(by_category.values())
    routed = {
        agent_slug: count
        for agent_slug, count in session.exec(
            select(MailMessage.routed_to, func.count())
            .where(col(MailMessage.routed_to).is_not(None))
            .group_by(col(MailMessage.routed_to))
        ).all()
        if agent_slug is not None
    }
    return MailStatsPublic(total=total, by_category=by_category, routed=routed)
