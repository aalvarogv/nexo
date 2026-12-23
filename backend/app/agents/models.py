import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Text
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
    error: str | None = Field(default=None, max_length=255)
    summary: str | None = Field(default=None, max_length=255)
    output: dict[str, Any] | None = Field(default=None, sa_type=JSON)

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
    """One e-mail as Pat stores it — deliberately reduced. No subject, no
    body, no recipients, no attachments: full bodies never leave the
    owner's machine (docs/decisions/0015-pat-gmail-imap-local-worker.md).
    Deleted after Pat's `config.retention_days` (30 by default).
    """

    __tablename__ = "mail_message"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # The provider's own id (the Message-ID header), for deduplication.
    provider_message_id: str = Field(max_length=255, unique=True, index=True)
    sender: str = Field(max_length=255)
    received_at: datetime = Field(index=True)
    # See app.agents.pat.classify.CATEGORIES.
    category: str = Field(max_length=20, index=True)
    confidence: float
    summary: str = Field(max_length=280)
    # {"dates": ["YYYY-MM-DD", ...], "tasks": ["...", ...]}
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


class MailMessagePublic(SQLModel):
    id: uuid.UUID
    sender: str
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


class MailMessagesPublic(SQLModel):
    data: list[MailMessagePublic]
    count: int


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
