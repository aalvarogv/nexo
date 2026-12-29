import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Literal, Optional, get_args

from pydantic import field_validator
from sqlalchemy import JSON, Text, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from app.models import get_datetime_utc


class Department(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(unique=True, index=True, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    colour: str = Field(max_length=50)
    is_paused: bool = False
    created_at: datetime = Field(default_factory=get_datetime_utc)

    agents: list[Agent] = Relationship(back_populates="department", cascade_delete=True)


class Agent(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    department_id: uuid.UUID = Field(
        foreign_key="department.id", nullable=False, ondelete="CASCADE"
    )
    slug: str = Field(unique=True, index=True, max_length=50)
    name: str = Field(max_length=255)
    description: str | None = Field(default=None, max_length=255)
    # Operational state: idle | running | paused | error
    status: str = Field(default="idle", max_length=20)
    # Configured mode: dry_run | live. New agents always start in dry_run.
    # Not yet enforced by the runner: see docs/agents/architecture.md section 4.
    mode: str = Field(default="dry_run", max_length=20)
    schedule: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    config: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # action_type -> autonomy level (0-4), see docs/agents/architecture.md §4
    autonomy: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    limits: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = Field(default_factory=get_datetime_utc)

    department: Department | None = Relationship(back_populates="agents")
    runs: list[AgentRun] = Relationship(back_populates="agent", cascade_delete=True)


class AgentRun(SQLModel, table=True):
    __tablename__ = "agent_run"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    # schedule | event | manual
    trigger: str = Field(max_length=20)
    # running | succeeded | failed | cancelled
    status: str = Field(default="running", max_length=20)
    started_at: datetime = Field(default_factory=get_datetime_utc)
    finished_at: datetime | None = Field(default=None)
    # A safe, owner-facing message only — see app.agents.core.errors. Never
    # a raw exception message: the full detail goes to the server log.
    error: str | None = Field(default=None, max_length=255)
    # Coarse cause bucket for the UI's failure catalogue (rate_limited |
    # auth | timeout | network | upstream_error | missing_config | stalled),
    # or None when the error didn't match a known cause — see
    # app.agents.core.errors.classify_run_error. Rows written before this
    # column existed keep it None.
    error_type: str | None = Field(default=None, max_length=30)
    summary: str | None = Field(default=None, max_length=255)
    output: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    # Set only when the failure is `RetryableFetchError` (see
    # app.agents.core.errors) — a transient condition (rate limit,
    # timeout, network), not a bug. `retry_after_seconds` is the failed
    # request's own `Retry-After` hint, when it had one; `is_due`
    # (app.agents.core.scheduler) and Centinela's playbook
    # (app.agents.centinela.playbooks) both read these.
    retryable: bool = Field(default=False)
    retry_after_seconds: float | None = Field(default=None)

    agent: Agent | None = Relationship(back_populates="runs")
    steps: list[AgentRunStep] = Relationship(
        back_populates="run",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "AgentRunStep.started_at"},
    )
    proposed_actions: list[ProposedAction] = Relationship(
        back_populates="run",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "ProposedAction.created_at"},
    )
    llm_calls: list[LlmCall] = Relationship(back_populates="run", cascade_delete=True)


class AgentRunStep(SQLModel, table=True):
    __tablename__ = "agent_run_step"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    name: str = Field(max_length=255)
    # running | succeeded | failed
    status: str = Field(default="running", max_length=20)
    started_at: datetime = Field(default_factory=get_datetime_utc)
    finished_at: datetime | None = Field(default=None)
    detail: str | None = Field(default=None, max_length=255)

    run: AgentRun | None = Relationship(back_populates="steps")


class ProposedAction(SQLModel, table=True):
    __tablename__ = "proposed_action"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    action_type: str = Field(max_length=100)
    payload_summary: str | None = Field(default=None, max_length=255)
    # Structured data an approved action's executor acts on (see
    # app.agents.core.executors) — only level-3 actions set this today;
    # levels 0-2 execute inline via a closure and never need it stored.
    payload: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    # 0-4, see docs/agents/architecture.md §4. Resolved by the rules engine
    # (app.agents.core.rules) from the agent's `autonomy` config at the time
    # the action was proposed, not read again afterwards.
    autonomy_level: int
    # informed (0, read-only) | executed (1/2, live) | simulated (1/2,
    # dry-run) | denied (4) | pending_approval/approved/rejected/expired (3)
    # | failed (1/2, live — the callback raised; see app.agents.core.rules)
    decision: str = Field(max_length=20)
    executed_at: datetime | None = Field(default=None)
    # Set only when decision == "failed": the callback's own exception
    # message, same truncation convention as AgentRun.error.
    error: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=get_datetime_utc)

    run: AgentRun | None = Relationship(back_populates="proposed_actions")
    # `Optional[Approval]`, not `Approval | None`: SQLAlchemy's forward-ref
    # resolver (clsregistry) can't parse the PEP 604 union spelling of a
    # not-yet-defined class name (Approval is defined further down this
    # file) — only the `typing.Optional[...]` spelling resolves correctly.
    approval: Optional[Approval] = Relationship(  # noqa: UP045
        back_populates="proposed_action", cascade_delete=True
    )


class LlmCall(SQLModel, table=True):
    """One model call made during a run. No agent produces these yet (all
    are currently deterministic, see docs/agents/architecture.md §5) — the
    table exists so token-usage stats (§7) have somewhere real to read
    from once one does, instead of being bolted on later.
    """

    __tablename__ = "llm_call"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    provider: str = Field(max_length=50)
    model: str = Field(max_length=100)
    input_tokens: int
    output_tokens: int
    latency_ms: int
    created_at: datetime = Field(default_factory=get_datetime_utc)

    run: AgentRun | None = Relationship(back_populates="llm_calls")


class Approval(SQLModel, table=True):
    """A pending decision on a level-3 proposed action. See
    docs/decisions/0008-approvals.md — resolving one is a human decision,
    never the rules engine's, so it happens outside `app.agents.core.rules`.
    """

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    proposed_action_id: uuid.UUID = Field(
        foreign_key="proposed_action.id",
        nullable=False,
        ondelete="CASCADE",
        unique=True,
    )
    # pending | approved | rejected | expired | failed (approved, but the
    # executor raised — the reason is in proposed_action.error)
    status: str = Field(default="pending", max_length=20)
    requested_at: datetime = Field(default_factory=get_datetime_utc)
    resolved_at: datetime | None = Field(default=None)
    expires_at: datetime
    # Audit trail for "edit before approving": the payload exactly as the
    # agent proposed it, and the owner's edited version (None if approved
    # or rejected untouched). `ProposedAction.payload` holds whatever was
    # actually executed, so original vs. executed is always recoverable.
    original_payload: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    edited_payload: dict[str, Any] | None = Field(default=None, sa_type=JSON)

    proposed_action: ProposedAction | None = Relationship(back_populates="approval")


class AgentMessage(SQLModel, table=True):
    """One agent-to-agent event. See docs/decisions/0009-agent-messaging.md.

    Deliberately not a generic pub/sub broker: who receives which event is
    fixed in code (docs/agents/architecture.md §13), not configurable data,
    so a message always names its one receiver — an event with several
    receivers is published once per receiver, not broadcast.
    """

    __tablename__ = "agent_message"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    from_agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    to_agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    event_type: str = Field(max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    consumed_at: datetime | None = Field(default=None)


class LlmJob(SQLModel, table=True):
    """A private-sensitivity LLM call waiting for the local worker (see
    docs/decisions/0011-local-worker.md) — the backend cannot reach Ollama
    directly, so a private call is queued here instead of made inline.
    """

    __tablename__ = "llm_job"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    prompt: str = Field(sa_type=Text)
    # The JSON schema (from a Pydantic model) the worker's result must
    # satisfy — see app.agents.providers.base.
    response_schema: dict[str, Any] = Field(sa_type=JSON)
    # pending | claimed | done | failed
    status: str = Field(default="pending", max_length=20)
    result: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    error: str | None = Field(default=None, max_length=255)
    # What to do with `result` once it's done, and anything that needs —
    # e.g. which application a cover letter belongs to. `None` for a job
    # nothing acts on beyond logging it (app.agents.core.llm's handler
    # registry; `purpose` with no registered handler is a no-op, not an
    # error, so an old job from before a handler existed still completes
    # cleanly).
    purpose: str | None = Field(default=None, max_length=60)
    context: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    claimed_at: datetime | None = Field(default=None)
    completed_at: datetime | None = Field(default=None)
    # How many claims of this job expired without a completion (its
    # worker died mid-job); see app.agents.core.llm.reclaim_stale_llm_jobs.
    attempts: int = Field(default=0)


class EvalCase(SQLModel, table=True):
    """One synthetic test case for an agent's decision logic. See
    docs/agents/architecture.md — every new agent from Block 6 onward
    ships with a set of these; `app.agents.core.evals` runs them.
    """

    __tablename__ = "eval_case"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agent_slug: str = Field(max_length=50, index=True)
    name: str = Field(max_length=255)
    input: dict[str, Any] = Field(sa_type=JSON)
    expected: dict[str, Any] = Field(sa_type=JSON)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class EvalResult(SQLModel, table=True):
    __tablename__ = "eval_result"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    eval_case_id: uuid.UUID = Field(
        foreign_key="eval_case.id", nullable=False, ondelete="CASCADE"
    )
    run_at: datetime = Field(default_factory=get_datetime_utc)
    actual: dict[str, Any] = Field(sa_type=JSON)
    passed: bool


class Notification(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    # Set when the notification announces a new level-3 approval, so the
    # bell can link straight to it in the inbox. Cascade: a notification
    # about an approval that no longer exists has nothing to point at.
    approval_id: uuid.UUID | None = Field(
        default=None, foreign_key="approval.id", nullable=True, ondelete="CASCADE"
    )
    # "public" | "private": whether `body` may leave Nexo (e.g. Telegram).
    # Private by default — see app.agents.core.notifications.external_text.
    sensitivity: str = Field(default="private", max_length=10)
    # in_app only for now; Telegram is a later roadmap step (architecture.md §11).
    channel: str = Field(default="in_app", max_length=20)
    title: str = Field(max_length=255)
    body: str = Field(max_length=500)
    # None while queued for a digest (see app.agents.core.notifications);
    # set once actually delivered.
    sent_at: datetime | None = Field(default=None)
    read_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class MailMessage(SQLModel, table=True):
    """One e-mail as Pat stores it — deliberately reduced. No body, no
    recipients, no attachments: full bodies never leave the owner's
    machine (docs/decisions/0015-pat-gmail-imap-local-worker.md, amended
    2026-12-23 to add `subject` — the ADR's own "Negative" consequence
    anticipated this as a one-column, additive change). Deleted after
    Pat's `config.retention_days` (30 by default), same as every other
    column here.
    """

    __tablename__ = "mail_message"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # The provider's own id (the Message-ID header), for deduplication.
    provider_message_id: str = Field(max_length=255, unique=True, index=True)
    sender: str = Field(max_length=255)
    # Cleaned the same way as the summary (links/addresses/long numbers
    # replaced); nullable only so rows ingested before this column existed
    # don't need a backfill — they age out within the retention window.
    subject: str | None = Field(default=None, max_length=255)
    received_at: datetime = Field(index=True)
    # See app.agents.pat.classify.CATEGORIES.
    category: str = Field(max_length=20, index=True)
    confidence: float
    summary: str = Field(max_length=280)
    # {"dates": [{"date": "YYYY-MM-DD", "kind": "deadline"|"event"|
    # "payment_due"|"mentioned", "label": "...", "status": "pending"|
    # "added"|"dismissed", "task_id": "<uuid>"|None}, ...],
    # "tasks": [{"text": "...", "status": ..., "task_id": ...,
    # "task_due_date": "YYYY-MM-DD"|None}, ...]}.
    # Rows stored before this shape existed keep their old bare-string
    # items until acted on (`app.agents.pat.routes.resolve_extracted_item`
    # normalises both shapes on read).
    extracted: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # not_needed (deterministic result was confident) | done (the local
    # model reviewed it) | failed (it tried and failed: deterministic result
    # kept) | skipped (no model available: mock mailbox)
    llm_status: str = Field(max_length=20)
    # Block 7b. Which agent this mail is for (computed from the category by
    # Pat's routing rules, stored as data only — nothing is published yet).
    routed_to: str | None = Field(default=None, max_length=50)
    # pending (approval open) | approved (waiting for the worker to write it
    # to Gmail) | saved | rejected | expired | failed. None: no draft.
    draft_status: str | None = Field(default=None, max_length=20)
    # The approved draft text, only between approval and the worker writing
    # it to Gmail; wiped as soon as it's saved or fails (ADR 0015).
    draft_body: str | None = Field(default=None, sa_type=Text)
    draft_approval_id: uuid.UUID | None = Field(
        default=None, foreign_key="approval.id", nullable=True, ondelete="SET NULL"
    )
    draft_approved_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    # Set once, when a task created from this mail (Task.source_mail_id) is
    # completed (app.api.routes.tasks.update_task) — Inbox shows "Task ·
    # <date>" either way, this only lets it also show the thread as handled.
    handled_at: datetime | None = Field(default=None)
    # Set once, the first time the owner opens this message in the Inbox
    # (app.agents.pat.routes.read_mail_message) — a real, if partial, proxy
    # for "opens" on the weekly Promotions clean-up card. Never set by the
    # worker: a message the owner never looked at must read as unopened.
    opened_at: datetime | None = Field(default=None)


class JobOffer(SQLModel, table=True):
    """A public job offer Florentino collected (docs/agents/florentino.md).
    Public data: the offer itself, plus Florentino's fit score against the
    owner's profile and CV (the explanation lists keywords only)."""

    __tablename__ = "job_offer"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # "<source>:<source's own id>", for deduplication.
    source_key: str = Field(max_length=255, unique=True, index=True)
    source: str = Field(max_length=30)
    title: str = Field(max_length=255)
    company: str = Field(max_length=255)
    company_domain: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    remote: bool = False
    url: str | None = Field(default=None, max_length=1000)
    description: str = Field(default="", sa_type=Text)
    posted_at: datetime | None = Field(default=None)
    fit_score: int = 0
    # {"matched": [...], "missing": [...], "reasons": [...]}
    fit_explanation: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # new | shortlisted | discarded | tracked (an application exists)
    status: str = Field(default="new", max_length=20, index=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class JobApplication(SQLModel, table=True):
    """One application the owner is tracking. Owner data: Florentino only
    ever proposes status changes (level 3), it never edits one itself."""

    __tablename__ = "job_application"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    offer_id: uuid.UUID | None = Field(
        default=None, foreign_key="job_offer.id", nullable=True, ondelete="SET NULL"
    )
    company: str = Field(max_length=255)
    company_domain: str | None = Field(default=None, max_length=255, index=True)
    role: str = Field(max_length=255)
    link: str | None = Field(default=None, max_length=1000)
    # saved | applied | interview | offer | rejected | ghosted
    status: str = Field(default="saved", max_length=20, index=True)
    applied_at: datetime | None = Field(default=None)
    last_contact_at: datetime | None = Field(default=None)
    interview_at: datetime | None = Field(default=None)
    notes: str | None = Field(default=None, max_length=2000)
    # Deterministic preparation pack (cover letter, answers, apply link),
    # built once and refreshed on demand. Never submitted anywhere.
    prep_pack: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
    # Set by the "Snooze 3 d" action (app.agents.florentino.routes) to quiet
    # the follow-up rule below until this moment, without touching
    # last_contact_at (which stays the true last-contact signal).
    followup_snoozed_until: datetime | None = Field(default=None)

    @property
    def needs_followup(self) -> bool:
        """True once 7+ days have passed with no reply on an application
        still waiting on one (docs/design/ui-guidelines.md "Pipeline") —
        computed live, not stored, so it's never stale."""
        if self.status not in ("applied", "interview"):
            return False
        last = self.last_contact_at or self.applied_at
        if last is None:
            return False
        if (
            self.followup_snoozed_until
            and self.followup_snoozed_until > get_datetime_utc()
        ):
            return False
        return get_datetime_utc() - last >= timedelta(days=7)


class CompanyNewsItem(SQLModel, table=True):
    """One interview-relevant point about a company, built by code from a
    single retrieved article — never written without one (ADR 0016)."""

    __tablename__ = "company_news_item"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # Normalised company name (see app.agents.florentino.news.company_key).
    company_key: str = Field(max_length=255, index=True)
    category: str = Field(max_length=30)
    # Florentino's own words, from the category and date — not the article.
    point: str = Field(max_length=300)
    headline: str = Field(max_length=300)
    url: str = Field(max_length=1000)
    source_domain: str = Field(max_length=255)
    published_at: datetime
    created_at: datetime = Field(default_factory=get_datetime_utc)


class CandidateDocument(SQLModel, table=True):
    """The owner's CV, uploaded as text. Private: stored only here, never in
    the repo, tests or fixtures; matched deterministically in-process."""

    __tablename__ = "candidate_document"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    kind: str = Field(default="cv", max_length=20, unique=True)
    filename: str = Field(max_length=255)
    content: str = Field(sa_type=Text)
    uploaded_at: datetime = Field(default_factory=get_datetime_utc)
    # A `florentino.facts.CvFacts` dump, cached so a cover letter doesn't
    # re-extract it every time: numbered facts the local model is allowed
    # to cite by id when drafting one. `None` until the local worker
    # completes that job, or if its answer didn't validate — a cover
    # letter falls back to the plain template either way.
    facts: dict[str, Any] | None = Field(default=None, sa_type=JSON)


class CheckinAnswer(SQLModel, table=True):
    """The owner's answer to Mourinho's question of the day. Private: it
    only ever becomes a draft the owner edits and posts himself."""

    __tablename__ = "checkin_answer"
    __table_args__ = (UniqueConstraint("answered_on", "question_key"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    question_key: str = Field(max_length=30)
    question: str = Field(max_length=255)
    answer: str = Field(max_length=1000)
    answered_on: date = Field(index=True)
    # Set once a content slot was planned from it, so it's used only once.
    used_in_slot_id: uuid.UUID | None = Field(default=None)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ContentSlot(SQLModel, table=True):
    """One planned LinkedIn post: when, what, and Mourinho's draft. The
    owner publishes by hand and may log the post's metrics afterwards."""

    __tablename__ = "content_slot"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    week_start: date = Field(index=True)
    day: date
    time: str = Field(max_length=5)
    theme: str | None = Field(default=None, max_length=100)
    topic: str = Field(max_length=255)
    format: str = Field(max_length=20)
    # checkin | task | habit_streak | idea
    source: str = Field(max_length=20)
    source_ref: uuid.UUID | None = Field(default=None)
    # The text the draft (template or LLM) was built from, frozen at
    # planning time: quality_issues()'s "no invented number" check reads
    # this, not the live source, so a habit streak that grows afterwards
    # can't make an old, correct draft look wrong.
    source_text: str | None = Field(default=None, sa_type=Text)
    draft: str | None = Field(default=None, sa_type=Text)
    # planned | drafted | ready | published | skipped
    status: str = Field(default="planned", max_length=20, index=True)
    # template | pending | enhanced | fallback — "enhanced"/"fallback" only
    # when config.llm_drafting_enabled asked the local model for a rewrite.
    draft_status: str = Field(default="template", max_length=20)
    published_url: str | None = Field(default=None, max_length=1000)
    impressions: int | None = None
    reactions: int | None = None
    comments: int | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
    # Set once, the first time this slot's status becomes "ready" (approved
    # — app.agents.mourinho.routes.update_slot), to the Plan task it creates
    # for the slot's own day ("Publish: <topic>"). Never set again, so
    # re-approving an edited draft doesn't create a second task.
    publish_task_id: uuid.UUID | None = Field(
        default=None, foreign_key="task.id", ondelete="SET NULL"
    )


class PostSource(SQLModel, table=True):
    """Marks a task or habit streak as already turned into a post, the
    way `CheckinAnswer.used_in_slot_id` does for check-in answers — kept
    separate because Task and Habit are shared domain models, not
    Mourinho's own, so they don't carry a Mourinho-specific column."""

    __tablename__ = "post_source"
    __table_args__ = (UniqueConstraint("source_type", "source_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # task | habit_streak
    source_type: str = Field(max_length=20)
    # A Task's id, or f"{habit_id}:{iso_year}-W{iso_week}" for a streak —
    # one habit can be a source again in a later week's fresh streak.
    source_id: str = Field(max_length=64)
    slot_id: uuid.UUID = Field(
        foreign_key="content_slot.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ReferencePost(SQLModel, table=True):
    """A post the owner pasted as a style reference. Kept as his note;
    never copied into a draft."""

    __tablename__ = "reference_post"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    text: str = Field(sa_type=Text)
    note: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=get_datetime_utc)


# Properties to return via the API


class DepartmentPublic(SQLModel):
    id: uuid.UUID
    name: str
    description: str | None
    colour: str
    is_paused: bool
    created_at: datetime


class DepartmentsPublic(SQLModel):
    data: list[DepartmentPublic]
    count: int


class AgentPublic(SQLModel):
    id: uuid.UUID
    department_id: uuid.UUID
    slug: str
    name: str
    description: str | None
    status: str
    mode: str
    schedule: dict[str, Any] | None
    config: dict[str, Any]
    autonomy: dict[str, Any]
    limits: dict[str, Any]
    created_at: datetime


class AgentsPublic(SQLModel):
    data: list[AgentPublic]
    count: int


# Owner-editable fields only: status is restricted further by the API
# (pause/resume) since the other values are set by the agent's own runs.
class AgentUpdate(SQLModel):
    mode: str | None = None
    status: str | None = None
    config: dict[str, Any] | None = None


class AgentRunPublic(SQLModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    error: str | None
    error_type: str | None
    retryable: bool
    retry_after_seconds: float | None
    summary: str | None
    output: dict[str, Any] | None


class AgentRunsPublic(SQLModel):
    data: list[AgentRunPublic]
    count: int


class AgentRunStepPublic(SQLModel):
    id: uuid.UUID
    run_id: uuid.UUID
    name: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    detail: str | None


class ProposedActionPublic(SQLModel):
    id: uuid.UUID
    run_id: uuid.UUID
    action_type: str
    payload_summary: str | None
    payload: dict[str, Any] | None
    autonomy_level: int
    decision: str
    executed_at: datetime | None
    error: str | None
    created_at: datetime


# One pending (or resolved) approval, joined with enough of its proposed
# action/agent to render an inbox row without a second round trip.
class ApprovalPublic(SQLModel):
    id: uuid.UUID
    proposed_action_id: uuid.UUID
    status: str
    requested_at: datetime
    resolved_at: datetime | None
    expires_at: datetime
    agent_id: uuid.UUID
    agent_name: str
    action_type: str
    payload_summary: str | None
    payload: dict[str, Any] | None
    original_payload: dict[str, Any] | None
    edited_payload: dict[str, Any] | None
    # JSON Schema of the action type's payload model; None means the
    # payload can't be edited (no contract to validate an edit against).
    payload_schema: dict[str, Any] | None
    # Server-computed, at response time, for pending approvals only (None
    # otherwise): the UI counts down from this rather than from its own
    # clock, so a skewed device clock can't misreport expiry.
    seconds_remaining: int | None
    # Why the action failed, when status is "failed".
    error: str | None


class ApprovalsPublic(SQLModel):
    data: list[ApprovalPublic]
    count: int


class ApprovalDecision(SQLModel):
    decision: str  # "approved" | "rejected"
    edited_payload: dict[str, Any] | None = None


# What the local worker (worker/ollama_worker.py) gets back from a claim —
# everything it needs to run the job and report back, nothing more.
class LlmJobSettings(SQLModel):
    # How long a claim lasts before the backend reclaims it; the worker's
    # model timeout must stay below this (it checks at startup).
    lease_seconds: int


class LlmJobClaim(SQLModel):
    id: uuid.UUID
    prompt: str
    response_schema: dict[str, Any]


class LlmJobCompletion(SQLModel):
    result: dict[str, Any] | None = None
    error: str | None = None


# What a screen whose content depends on a private LLM job (Florentino's
# cover letter, Mourinho's content plan) shows instead of looking empty or
# stuck — see app.agents.core.llm.check_local_worker_health.
class LocalWorkerStatusPublic(SQLModel):
    pending_since: datetime | None
    offline: bool
    # How many LlmJob rows are waiting right now (pending or claimed),
    # for the Agents "Your PC" card — not just the oldest one.
    queue_length: int
    # Scheduled runs of a worker-dependent agent that ended in `failed`
    # in the last 7 days — a real, computed proxy for "missed runs", not
    # "never started at all" (that would need walking the cron schedule
    # day by day, out of scope for this card). See
    # app.agents.core.llm.count_missed_runs_last_7_days.
    missed_runs_last_7_days: int


class AgentTimelineBlockPublic(SQLModel):
    agent_id: uuid.UUID
    agent_name: str
    agent_slug: str
    run_id: uuid.UUID
    # "planned" is the only kind with no real `run_id` (a nil UUID), since
    # nothing has run yet — see app.agents.core.timeline.build_timeline for
    # exactly how each kind is decided.
    kind: Literal["cloud", "local_worker", "failed", "planned"]
    started_at: datetime
    finished_at: datetime | None
    label: str


class AgentTimelinePublic(SQLModel):
    day: date
    now: datetime
    blocks: list[AgentTimelineBlockPublic]


class CostUsageMetricPublic(SQLModel):
    name: str
    # None means genuinely not tracked yet — the UI shows "Not tracked
    # yet" for that line rather than a fabricated number (see
    # app.agents.core.cost_usage).
    value: float | None
    unit: str
    tracked: bool


class CostUsagePublic(SQLModel):
    euros_spent_this_month: float
    metrics: list[CostUsageMetricPublic]


class MailMessagePublic(SQLModel):
    id: uuid.UUID
    sender: str
    subject: str | None
    received_at: datetime
    category: str
    confidence: float
    summary: str
    extracted: dict[str, Any]
    llm_status: str
    routed_to: str | None
    draft_status: str | None
    draft_approval_id: uuid.UUID | None
    created_at: datetime
    handled_at: datetime | None
    opened_at: datetime | None


class MailMessagesPublic(SQLModel):
    data: list[MailMessagePublic]
    count: int


class MailStatsPublic(SQLModel):
    """Counts for the Inbox screen's filter chips and subtext — grouped
    aggregates only, never a second way to list messages."""

    total: int
    by_category: dict[str, int]
    routed: dict[str, int]
    # How many stored messages are from a VIP sender (store.is_vip_sender),
    # 0 with no VIP senders configured. Capped the same way
    # vip_unhandled_mail is, for the same reason.
    vip_count: int


class AgentRunWithSteps(AgentRunPublic):
    steps: list[AgentRunStepPublic]
    proposed_actions: list[ProposedActionPublic]


# One agent's outcome from a `POST /agents/trigger-due` sweep — see
# docs/decisions/0006-generalised-agent-scheduling.md. Replaces the former
# per-agent `AgentScheduledTriggerResult` (one `trigger-scheduled` call per
# agent, one GitHub Actions workflow per agent).
class AgentTriggerDueEntry(SQLModel):
    slug: str
    status: str  # "ran" | "skipped" | "error"
    reason: str | None = None
    run_id: uuid.UUID | None = None


class AgentsTriggerDueResult(SQLModel):
    data: list[AgentTriggerDueEntry]


class AgentRefreshResult(SQLModel):
    status: str  # "fresh" | "running" | "refreshing"


# Overview: AgentPublic plus the computed fields the Agents overview page
# needs (architecture.md §10) — computed on read, never stored.
class AgentOverviewPublic(AgentPublic):
    current_step: str | None
    last_run_at: datetime | None
    last_run_status: str | None
    next_run_at: datetime | None
    # succeeded / (succeeded + failed) over the last 7 days; None if there
    # were no finished runs in that window at all (not the same as 0%).
    success_rate_7d: float | None


class AgentsOverviewPublic(SQLModel):
    data: list[AgentOverviewPublic]
    count: int


class AgentHandoffPublic(SQLModel):
    """One (from, to, event type) pair of agent-to-agent messages, counted
    over a trailing window — individual AgentMessage rows stay internal
    (ADR 0009), only this grouped, read-only summary is exposed."""

    from_agent: str
    to_agent: str
    event_type: str
    count: int


class AgentHandoffsPublic(SQLModel):
    data: list[AgentHandoffPublic]


class NotificationPublic(SQLModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    run_id: uuid.UUID
    approval_id: uuid.UUID | None
    channel: str
    title: str
    body: str
    sent_at: datetime | None
    read_at: datetime | None
    created_at: datetime


class NotificationsPublic(SQLModel):
    data: list[NotificationPublic]
    count: int
    unread_count: int


# Stats page (architecture.md §7). All computed on read from agent_run /
# proposed_action / llm_call for the requested period — nothing here is
# stored by hand.
class AgentStatsPublic(SQLModel):
    agent_id: uuid.UUID
    agent_name: str
    department_id: uuid.UUID
    department_name: str
    runs_count: int
    executed_actions_count: int
    # succeeded / (succeeded + failed) finished runs in the period; None if
    # there were none (not the same as 0%).
    success_rate: float | None
    avg_duration_seconds: float | None
    denied_actions_count: int
    # denied / total proposed actions in the period; None if there were none.
    rejection_rate: float | None
    is_stalled: bool
    input_tokens: int
    output_tokens: int
    # Fraction of this agent's eval cases whose most recent EvalResult
    # passed. None if the agent has no eval cases registered yet (not the
    # same as 0%) — see app.agents.core.evals.
    eval_accuracy: float | None


class AgentsStatsPublic(SQLModel):
    period_days: int
    data: list[AgentStatsPublic]


# Florentino (Block 9). See docs/agents/florentino.md.

ApplicationStatus = Literal[
    "saved", "applied", "interview", "offer", "rejected", "ghosted"
]
APPLICATION_STATUSES: tuple[str, ...] = get_args(ApplicationStatus)
OFFER_STATUSES = ("new", "shortlisted", "discarded", "tracked")


class JobOfferPublic(SQLModel):
    id: uuid.UUID
    source: str
    title: str
    company: str
    company_domain: str | None
    location: str | None
    remote: bool
    url: str | None
    description: str
    posted_at: datetime | None
    fit_score: int
    fit_explanation: dict[str, Any]
    status: str
    created_at: datetime


class JobOffersPublic(SQLModel):
    data: list[JobOfferPublic]
    count: int


class JobOfferUpdate(SQLModel):
    # "tracked" is only reached by creating an application from the offer.
    status: Literal["new", "shortlisted", "discarded"]


_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")


def _check_link(link: str | None) -> str | None:
    # Rendered as an <a href>: only web links, never javascript: or data:.
    if link is not None and not link.lower().startswith(("https://", "http://")):
        raise ValueError("link must start with http:// or https://")
    return link


def _check_domain(domain: str | None) -> str | None:
    if domain is None:
        return None
    domain = domain.strip().lower().removeprefix("www.")
    if not _DOMAIN.match(domain):
        raise ValueError("company_domain must be a bare domain, e.g. example.com")
    return domain


class _ApplicationFields(SQLModel):
    @field_validator("link", check_fields=False)
    @classmethod
    def _link(cls, link: str | None) -> str | None:
        return _check_link(link)

    @field_validator("company_domain", check_fields=False)
    @classmethod
    def _domain(cls, domain: str | None) -> str | None:
        return _check_domain(domain)


class JobApplicationCreate(_ApplicationFields):
    company: str = Field(min_length=1, max_length=255)
    company_domain: str | None = Field(default=None, max_length=255)
    role: str = Field(min_length=1, max_length=255)
    link: str | None = Field(default=None, max_length=1000)
    status: ApplicationStatus = "saved"
    applied_at: datetime | None = None
    interview_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    offer_id: uuid.UUID | None = None


class JobApplicationUpdate(_ApplicationFields):
    company: str | None = Field(default=None, min_length=1, max_length=255)
    company_domain: str | None = Field(default=None, max_length=255)
    role: str | None = Field(default=None, min_length=1, max_length=255)
    link: str | None = Field(default=None, max_length=1000)
    status: ApplicationStatus | None = None
    applied_at: datetime | None = None
    last_contact_at: datetime | None = None
    interview_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class JobApplicationPublic(SQLModel):
    id: uuid.UUID
    offer_id: uuid.UUID | None
    company: str
    company_domain: str | None
    role: str
    link: str | None
    status: str
    applied_at: datetime | None
    last_contact_at: datetime | None
    interview_at: datetime | None
    notes: str | None
    prep_pack: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    needs_followup: bool = False


class JobApplicationsPublic(SQLModel):
    data: list[JobApplicationPublic]
    count: int


class ApplicationStatsPublic(SQLModel):
    total: int
    by_status: dict[str, int]
    # Applications that got any answer (interview, offer or rejected) over
    # those sent (everything but "saved"); None with nothing sent yet.
    response_rate: float | None


class CompanyNewsItemPublic(SQLModel):
    id: uuid.UUID
    category: str
    point: str
    headline: str
    url: str
    source_domain: str
    published_at: datetime


class CompanyBriefPublic(SQLModel):
    company: str
    # Facts from the offer itself (no external source needed).
    facts: list[str]
    news: list[CompanyNewsItemPublic]
    # Shown when `news` is empty: never an invented point.
    news_note: str | None
    # "gdelt" | "mock" — lets the UI attribute news to the GDELT Project
    # (ADR 0016) only when it actually came from there.
    news_source: str


class CandidateDocumentPublic(SQLModel):
    """Metadata only: the CV text never goes back over the API."""

    filename: str
    uploaded_at: datetime
    characters: int


# Mourinho (Block 10). See docs/agents/mourinho.md.

SlotStatus = Literal["planned", "drafted", "ready", "published", "skipped"]


class CheckinQuestionPublic(SQLModel):
    question_key: str
    question: str
    day: date
    answer: str | None


class CheckinAnswerCreate(SQLModel):
    answer: str = Field(max_length=1000)

    @field_validator("answer")
    @classmethod
    def _not_blank(cls, answer: str) -> str:
        answer = answer.strip()
        if not answer:
            raise ValueError("answer can't be blank")
        return answer


class ContentSlotPublic(SQLModel):
    id: uuid.UUID
    week_start: date
    day: date
    time: str
    theme: str | None
    topic: str
    format: str
    source: str
    draft: str | None
    status: str
    draft_status: str
    published_url: str | None
    impressions: int | None
    reactions: int | None
    comments: int | None
    # Knowledge-base checks the current draft fails (empty: it passes).
    issues: list[str] = []
    publish_task_id: uuid.UUID | None = None


class ContentPlanPublic(SQLModel):
    week_start: date
    data: list[ContentSlotPublic]


class ContentSlotUpdate(SQLModel):
    draft: str | None = Field(default=None, max_length=3000)
    status: SlotStatus | None = None
    published_url: str | None = Field(default=None, max_length=1000)
    impressions: int | None = Field(default=None, ge=0, le=100_000_000)
    reactions: int | None = Field(default=None, ge=0, le=100_000_000)
    comments: int | None = Field(default=None, ge=0, le=100_000_000)

    @field_validator("published_url")
    @classmethod
    def _url(cls, link: str | None) -> str | None:
        return _check_link(link)


class ReferencePostCreate(SQLModel):
    text: str = Field(min_length=1, max_length=3000)
    note: str | None = Field(default=None, max_length=255)


class ReferencePostPublic(SQLModel):
    id: uuid.UUID
    text: str
    note: str | None
    created_at: datetime


class ReferencePostsPublic(SQLModel):
    data: list[ReferencePostPublic]
    count: int


class KnowledgeTipPublic(SQLModel):
    key: str
    tip: str
    source: str
    source_url: str
