"""Turning analysed mail into stored rows, and deleting them on time.

`ProcessedMail` is the one shape both mail sources produce — the mock
path in-process, the local worker over the ingest endpoint — so the
backend validates and stores worker results exactly like its own. It is
also everything Neon ever holds about an e-mail (ADR 0015).
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import Session, col, delete, func, select

from app import crud
from app.agents.models import Agent, MailMessage, MailStatsPublic
from app.agents.pat import classify
from app.agents.pat.provider import RawMailMessage
from app.models import TaskCreate

DateKind = Literal["deadline", "event", "payment_due", "mentioned"]


class ExtractedDate(BaseModel):
    """One date Pat found, with what it's for and a one-line label — see
    `classify.extract_dates`. The model's own dates are never trusted
    (`classify.parse_llm_result`'s comment), so this always comes from the
    deterministic rules, which alone have the sentence context for a kind."""

    model_config = ConfigDict(extra="forbid")

    date: date
    kind: DateKind
    label: str = Field(max_length=classify.TASK_MAX_CHARS)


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
    dates: list[ExtractedDate] = Field(
        default_factory=list, max_length=classify.MAX_DATES
    )
    tasks: list[str] = Field(default_factory=list, max_length=classify.MAX_TASKS)
    llm_status: LlmStatus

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
        dates=[ExtractedDate.model_validate(d) for d in analysis.dates],
        tasks=analysis.tasks,
        llm_status=llm_status,
    )


def important_senders_for(agent: Agent) -> frozenset[str]:
    senders = agent.config.get("important_senders", [])
    if not isinstance(senders, list):
        return frozenset()
    return frozenset(s.strip().lower() for s in senders if isinstance(s, str))


def vip_senders_for(agent: Agent) -> frozenset[str]:
    """Entries are either a full address or a whole domain, written
    "@domain.example" — `is_vip_sender` below tells them apart."""
    senders = agent.config.get("vip_senders", [])
    if not isinstance(senders, list):
        return frozenset()
    return frozenset(s.strip().lower() for s in senders if isinstance(s, str))


def is_vip_sender(sender: str, vip_senders: frozenset[str]) -> bool:
    address = classify.sender_address(sender)
    if address in vip_senders:
        return True
    domain = address.rsplit("@", 1)[-1]
    return f"@{domain}" in vip_senders


def vip_unhandled_mail(
    session: Session, agent: Agent, *, limit: int = 5
) -> list[MailMessage]:
    """Unhandled mail from a VIP sender, most recent first — Today's
    "Needs you" strip surfaces these without waiting for a notification."""
    vip_senders = vip_senders_for(agent)
    if not vip_senders:
        return []
    rows = session.exec(
        select(MailMessage)
        .where(col(MailMessage.handled_at).is_(None))
        .order_by(col(MailMessage.received_at).desc())
        .limit(500)
    ).all()
    matched = [m for m in rows if is_vip_sender(m.sender, vip_senders)]
    return matched[:limit]


class PromotionsDigestEntry(BaseModel):
    sender: str
    count: int
    opened: int


def promotions_digest(
    session: Session, *, since: datetime
) -> list[PromotionsDigestEntry]:
    """One row per sender, for the weekly Promotions clean-up card: how
    much mail they sent since `since`, and how many of those the owner
    actually opened (`MailMessage.opened_at`) — a real, if partial, proxy
    for "opens" since nothing tracks pixel/link opens here."""
    rows = session.exec(
        select(MailMessage).where(
            col(MailMessage.category) == "promotions",
            col(MailMessage.received_at) >= since,
        )
    ).all()
    by_sender: dict[str, PromotionsDigestEntry] = {}
    for row in rows:
        entry = by_sender.setdefault(
            row.sender, PromotionsDigestEntry(sender=row.sender, count=0, opened=0)
        )
        entry.count += 1
        if row.opened_at is not None:
            entry.opened += 1
    return sorted(by_sender.values(), key=lambda e: e.count, reverse=True)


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
) -> list[MailMessage]:
    """Caller has already filtered with `new_messages`. Doesn't commit:
    runs inside the rules engine's gated callback, which owns that.
    Drafting a reply is on request only now (Inbox's "Draft a reply"
    button, app.agents.pat.drafts.request_draft_reply) — nothing here
    drafts automatically."""
    stored: list[MailMessage] = []
    for message in messages:
        row = MailMessage(
            provider_message_id=message.provider_message_id,
            sender=message.sender,
            subject=message.subject or None,
            received_at=message.received_at,
            category=message.category,
            confidence=message.confidence,
            summary=message.summary,
            # Every item starts "pending": the owner can still "Add to
            # Plan" or "Dismiss" it (see `app.agents.pat.routes.
            # resolve_extracted_item`). `task_id` is set once "Add to Plan"
            # creates a `Task` for it.
            extracted={
                "dates": [
                    {
                        "date": d.date.isoformat(),
                        "kind": d.kind,
                        "label": d.label,
                        "status": "pending",
                        "task_id": None,
                    }
                    for d in message.dates
                ],
                "tasks": [
                    {"text": t, "status": "pending", "task_id": None}
                    for t in message.tasks
                ],
            },
            llm_status=message.llm_status,
            # Computed here from the validated category, never taken
            # from the worker.
            routed_to=classify.route_for(message.category),
        )
        session.add(row)
        stored.append(row)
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


MAX_STATS_VIP_SCAN = 2000


def build_mail_stats(session: Session, agent: Agent | None) -> MailStatsPublic:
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
    vip_senders = vip_senders_for(agent) if agent else frozenset()
    vip_count = 0
    if vip_senders:
        senders = session.exec(
            select(MailMessage.sender)
            .order_by(col(MailMessage.received_at).desc())
            .limit(MAX_STATS_VIP_SCAN)
        ).all()
        vip_count = sum(1 for sender in senders if is_vip_sender(sender, vip_senders))
    return MailStatsPublic(
        total=total, by_category=by_category, routed=routed, vip_count=vip_count
    )


# --- Extracted item actions (Inbox "Add to Plan" / "Dismiss") ----------

ItemGroup = Literal["tasks", "dates"]
ItemAction = Literal["add_to_plan", "dismiss"]


class ExtractedItemNotFoundError(ValueError):
    pass


class ExtractedItemAlreadyResolvedError(ValueError):
    pass


def _normalise_item(group: ItemGroup, item: Any) -> dict[str, Any]:
    """Every item read back is a dict with a status, whichever shape it
    was stored in: old rows (from before this feature) hold a bare string
    — the task text, or the ISO date — with no status at all yet."""
    if isinstance(item, dict):
        return {"status": "pending", "task_id": None, "task_due_date": None, **item}
    if group == "tasks":
        return {
            "text": item,
            "status": "pending",
            "task_id": None,
            "task_due_date": None,
        }
    return {
        "date": item,
        "kind": "mentioned",
        "label": item,
        "status": "pending",
        "task_id": None,
        "task_due_date": None,
    }


def resolve_extracted_item(
    session: Session,
    message: MailMessage,
    *,
    group: ItemGroup,
    index: int,
    action: ItemAction,
    owner_id: uuid.UUID,
    title: str | None = None,
    due_date: date | None = None,
) -> MailMessage:
    """ "Add to Plan" creates a real `Task` and marks the item "added";
    "Dismiss" just marks it "dismissed". Either way the item never goes
    back to "pending" — each extracted item is resolved once."""
    items = [_normalise_item(group, item) for item in message.extracted.get(group, [])]
    if not 0 <= index < len(items):
        raise ExtractedItemNotFoundError(f"no {group}[{index}] on this message")
    item = items[index]
    if item["status"] != "pending":
        raise ExtractedItemAlreadyResolvedError(f"{group}[{index}] is already resolved")

    if action == "add_to_plan":
        if title is None:
            raise ValueError("title is required to add a task to the Plan")
        task = crud.create_task(
            session=session,
            task_in=TaskCreate(
                title=title, due_date=due_date, source_mail_id=message.id
            ),
            owner_id=owner_id,
        )
        item["status"] = "added"
        item["task_id"] = str(task.id)
        # Denormalised so Inbox can show "Task · <date>" without a second
        # fetch per item; the task row (not this copy) is what stays current
        # if the owner later reschedules it from Plan.
        item["task_due_date"] = due_date.isoformat() if due_date else None
    else:
        item["status"] = "dismissed"

    extracted = dict(message.extracted)
    extracted[group] = items
    message.extracted = extracted
    session.add(message)
    session.commit()
    session.refresh(message)
    return message
