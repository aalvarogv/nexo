import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON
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
    # 0-4, see docs/agents/architecture.md §4. Resolved by the rules engine
    # (app.agents.core.rules) from the agent's `autonomy` config at the time
    # the action was proposed, not read again afterwards.
    autonomy_level: int
    # informed (0, read-only) | executed (1/2, live) | simulated (1/2,
    # dry-run) | denied (4, or 3 until approvals exist)
    decision: str = Field(max_length=20)
    executed_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=get_datetime_utc)

    run: AgentRun | None = Relationship(back_populates="proposed_actions")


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


class Notification(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    agent_id: uuid.UUID = Field(
        foreign_key="agent.id", nullable=False, ondelete="CASCADE"
    )
    run_id: uuid.UUID = Field(
        foreign_key="agent_run.id", nullable=False, ondelete="CASCADE"
    )
    # in_app only for now; Telegram is a later roadmap step (architecture.md §11).
    channel: str = Field(default="in_app", max_length=20)
    title: str = Field(max_length=255)
    body: str = Field(max_length=500)
    # None while queued for a digest (see app.agents.core.notifications);
    # set once actually delivered.
    sent_at: datetime | None = Field(default=None)
    read_at: datetime | None = Field(default=None)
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
    autonomy_level: int
    decision: str
    executed_at: datetime | None
    created_at: datetime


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


class AgentsStatsPublic(SQLModel):
    period_days: int
    data: list[AgentStatsPublic]
