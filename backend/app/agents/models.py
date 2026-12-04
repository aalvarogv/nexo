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
    steps: list[AgentRunStep] = Relationship(back_populates="run", cascade_delete=True)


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


class AgentRunWithSteps(AgentRunPublic):
    steps: list[AgentRunStepPublic]


class AgentScheduledTriggerResult(SQLModel):
    status: str  # "ran" | "skipped"
    reason: str | None = None
    run_id: uuid.UUID | None = None


class AgentRefreshResult(SQLModel):
    status: str  # "fresh" | "running" | "refreshing"
