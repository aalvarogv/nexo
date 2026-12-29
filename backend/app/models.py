import uuid
from datetime import UTC, date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, model_validator
from pydantic import Field as PydanticField
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    tasks: list[Task] = Relationship(back_populates="owner", cascade_delete=True)
    habits: list[Habit] = Relationship(back_populates="owner", cascade_delete=True)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


def validate_task_due_time(due_date: date | None, due_time: time | None) -> None:
    """A time of day on an undated task is meaningless.

    Called by every task-creating/updating path (crud.create_task, and both
    task routes for the update case, which must check the merged state
    against the stored row) so the invariant holds regardless of entry point.
    """
    if due_time is not None and due_date is None:
        raise ValueError("due_time requires a due_date")


# date.weekday(): 0 = Monday .. 6 = Sunday.
WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
RECURRENCE_FREQUENCIES = ("daily", "weekly")
TASK_PRIORITIES = ("high", "medium", "low")
# The life area a task belongs to (docs/design/ui-guidelines.md §3: "Task and
# item tags use the colour of the life area they belong to"), not the agent
# that created it. Optional — plenty of tasks (most, today) don't need one.
TASK_LIFE_AREAS = ("work", "study", "health", "personal")


def validate_task_priority(priority: str) -> None:
    if priority not in TASK_PRIORITIES:
        raise ValueError(f"priority must be one of {TASK_PRIORITIES}")


def validate_task_life_area(life_area: str | None) -> None:
    if life_area is not None and life_area not in TASK_LIFE_AREAS:
        raise ValueError(f"life_area must be one of {TASK_LIFE_AREAS}")


# Shared properties
class TaskRecurrenceBase(SQLModel):
    # "daily" | "weekly" — plain str, not Literal: this base also backs the
    # TaskRecurrence table model, and SQLModel can't map typing.Literal to a
    # column type. validate_task_recurrence checks it's one of the two.
    frequency: str = Field(max_length=10)
    # Comma-separated, distinct subset of WEEKDAY_CODES (e.g. "mon,wed,fri").
    # Only for "weekly" — always None for "daily" (validate_task_recurrence).
    weekdays: str | None = Field(default=None, max_length=27)
    # Exactly one of end_date/end_count is set (validate_task_recurrence).
    end_date: date | None = Field(default=None)
    end_count: int | None = Field(default=None, ge=1, le=366)


# Properties to receive on task creation, nested under TaskCreate.recurrence
class TaskRecurrenceCreate(TaskRecurrenceBase):
    pass


# Database model, database table inferred from class name
class TaskRecurrence(TaskRecurrenceBase, table=True):
    __tablename__ = "task_recurrence"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)

    tasks: list[Task] = Relationship(back_populates="recurrence")


def validate_task_recurrence(
    recurrence: TaskRecurrenceCreate, due_date: date | None
) -> None:
    """Checked once, on creation — a recurrence rule itself is never edited.

    `due_date` is the series' own start date (TaskCreate.due_date), always
    required since every generated instance needs somewhere to start from.
    """
    if due_date is None:
        raise ValueError("a recurring task needs a due_date to start from")
    if recurrence.frequency not in RECURRENCE_FREQUENCIES:
        raise ValueError(f"frequency must be one of {RECURRENCE_FREQUENCIES}")
    if recurrence.frequency == "weekly":
        chosen = recurrence.weekdays.split(",") if recurrence.weekdays else []
        if not chosen:
            raise ValueError("weekly recurrence needs at least one weekday")
        if len(set(chosen)) != len(chosen) or not set(chosen) <= set(WEEKDAY_CODES):
            raise ValueError("weekdays must be distinct values from mon..sun")
    elif recurrence.weekdays:
        raise ValueError("daily recurrence doesn't take weekdays")
    if (recurrence.end_date is None) == (recurrence.end_count is None):
        raise ValueError("recurrence needs exactly one of end_date or end_count")
    if recurrence.end_date is not None and recurrence.end_date < due_date:
        raise ValueError("recurrence end_date can't be before its start due_date")


# Shared properties
class TaskBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = Field(default=None)
    due_time: time | None = Field(default=None)
    is_completed: bool = False
    # High/medium/low (TASK_PRIORITIES); drives the Plan task card's left
    # border and chip (docs/design/ui-guidelines.md §6). Medium is the
    # natural-language add flow's default when the owner doesn't pick one.
    priority: str = Field(default="medium", max_length=10)
    # work | study | health | personal (TASK_LIFE_AREAS), or None — the Plan
    # task card's section tag. Unset by every creation path today (natural-
    # language add has no syntax for it yet); only settable from a task's
    # own edit dialog.
    life_area: str | None = Field(default=None, max_length=20)
    # Estimated minutes, parsed from quick-add syntax like "30m" / "1h"
    # (docs/design/ui-review-decisions.md fix pass, "Plan"); drives the week
    # grid's per-day load bar. Defaults to a nominal 30 minutes when nothing
    # is parsed — a guess, not a real estimate, same spirit as the flat
    # per-task hour this field replaces.
    duration_minutes: int = Field(default=30, ge=5, le=24 * 60)


# Properties to receive on task creation
class TaskCreate(TaskBase):
    # When set, due_date is the series' start and this creates one
    # independent Task per generated date instead of a single task — see
    # crud.create_task / crud.create_recurring_tasks.
    recurrence: TaskRecurrenceCreate | None = None
    # Set only by app.agents.pat.store.resolve_extracted_item when a task is
    # created from an email's extracted item ("Add to Plan") — the public
    # POST /tasks/ endpoint also accepts it, but nothing in the UI sets it
    # directly; ownership of the task itself is still owner_id-gated.
    source_mail_id: uuid.UUID | None = None
    # Set only by app.agents.florentino.routes' follow-up-task endpoint, for
    # a "Follow up: <role> at <company>" task created from an application
    # that's gone 7+ days without a reply (docs/design/ui-guidelines.md
    # "Pipeline"). Same not-directly-settable-from-the-UI pattern as
    # source_mail_id above.
    source_application_id: uuid.UUID | None = None


# Properties to receive on task update
class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = Field(default=None)
    due_time: time | None = Field(default=None)
    is_completed: bool | None = None
    priority: str | None = Field(default=None, max_length=10)
    life_area: str | None = Field(default=None, max_length=20)
    duration_minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    # Only meaningful when the task has a recurrence_id. "future" also
    # applies title/description/due_time to every sibling task due on or
    # after this one — never due_date or is_completed, which stay
    # per-instance. Not a stored column: popped before sqlmodel_update.
    apply_to: Literal["this", "future"] = "this"


# Database model, database table inferred from class name
class Task(TaskBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    # Set/cleared by the API whenever is_completed flips; lets Mourinho
    # (app/agents/mourinho/sources.py) pick "recently completed" tasks,
    # which is_completed alone can't say.
    completed_at: datetime | None = Field(default=None)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="tasks")
    recurrence_id: uuid.UUID | None = Field(
        default=None, foreign_key="task_recurrence.id", ondelete="SET NULL"
    )
    recurrence: TaskRecurrence | None = Relationship(back_populates="tasks")
    # The email this task was created from ("Add to Plan" on an extracted
    # item — app.agents.pat.store.resolve_extracted_item), if any. No
    # Python relationship to app.agents.models.MailMessage: that module
    # already imports from here, so a back-reference would be circular;
    # app.api.routes.tasks reads the row directly by id when it needs it.
    source_mail_id: uuid.UUID | None = Field(
        default=None, foreign_key="mail_message.id", ondelete="SET NULL"
    )
    # The job_application this "Follow up" task was created for, if any. No
    # Python relationship to app.agents.models.JobApplication for the same
    # circular-import reason as source_mail_id above.
    source_application_id: uuid.UUID | None = Field(
        default=None, foreign_key="job_application.id", ondelete="SET NULL"
    )


# Properties to return via API, id is always required
class TaskPublic(TaskBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None
    completed_at: datetime | None = None
    recurrence_id: uuid.UUID | None = None
    source_mail_id: uuid.UUID | None = None
    source_application_id: uuid.UUID | None = None


class TasksPublic(SQLModel):
    data: list[TaskPublic]
    count: int


HABIT_TYPES = {"boolean", "numeric"}
# Which Baymax-synced metric fills a habit automatically, see
# docs/agents/baymax.md "Actions and autonomy". None means manual
# check-in only.
HABIT_AUTO_FILL_SOURCES = {"steps", "sleep_hours", "workout"}
_NUMERIC_AUTO_FILL_SOURCES = {"steps", "sleep_hours"}


def validate_habit_fields(
    type_: str,
    target: float | None,
    unit: str | None,
    auto_fill_source: str | None,
) -> None:
    """Shared by `HabitCreate` and the update route (which needs the
    habit's existing `type`, not resent on every PATCH — see
    `app.api.routes.habits.update_habit`)."""
    if type_ not in HABIT_TYPES:
        raise ValueError(f"type must be one of {sorted(HABIT_TYPES)}")
    if type_ == "numeric" and (target is None or unit is None):
        raise ValueError("numeric habits require both target and unit")
    if type_ == "boolean" and (target is not None or unit is not None):
        raise ValueError("boolean habits cannot have a target or unit")
    if auto_fill_source is not None:
        if auto_fill_source not in HABIT_AUTO_FILL_SOURCES:
            raise ValueError(
                f"auto_fill_source must be one of {sorted(HABIT_AUTO_FILL_SOURCES)}"
            )
        if auto_fill_source == "workout" and type_ != "boolean":
            raise ValueError("'workout' only fills boolean habits")
        if auto_fill_source in _NUMERIC_AUTO_FILL_SOURCES and type_ != "numeric":
            raise ValueError(f"'{auto_fill_source}' only fills numeric habits")


# Shared properties
class HabitBase(SQLModel):
    name: str = Field(min_length=1, max_length=255)
    type: str = Field(max_length=20)
    target: float | None = Field(default=None)
    unit: str | None = Field(default=None, max_length=50)
    auto_fill_source: str | None = Field(default=None, max_length=20)
    is_archived: bool = False


# Properties to receive on habit creation
class HabitCreate(HabitBase):
    @model_validator(mode="after")
    def _validate(self) -> HabitCreate:
        validate_habit_fields(self.type, self.target, self.unit, self.auto_fill_source)
        return self


# Properties to receive on habit update. `type` is intentionally not
# editable: entries already logged under one type (e.g. numeric) would be
# meaningless under the other — delete and recreate instead.
class HabitUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    target: float | None = Field(default=None)
    unit: str | None = Field(default=None, max_length=50)
    auto_fill_source: str | None = Field(default=None, max_length=20)
    is_archived: bool | None = None


# Database model, database table inferred from class name
class Habit(HabitBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="habits")
    entries: list[HabitEntry] = Relationship(
        back_populates="habit",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "HabitEntry.date"},
    )


# Properties to return via API, id is always required
class HabitPublic(HabitBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime


class HabitsPublic(SQLModel):
    data: list[HabitPublic]
    count: int


# One day's check-in for a habit. `done` is always set — for a numeric
# habit it's computed from `value >= target` at write time (see
# app.api.routes.habits and app.agents.baymax.agent), denormalised so
# reading a streak never needs to join back to the habit.
class HabitEntryBase(SQLModel):
    date: date
    done: bool = False
    value: float | None = Field(default=None)


# Database model, database table inferred from class name
class HabitEntry(HabitEntryBase, table=True):
    __tablename__ = "habit_entry"
    __table_args__ = (UniqueConstraint("habit_id", "date"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    habit_id: uuid.UUID = Field(
        foreign_key="habit.id", nullable=False, ondelete="CASCADE"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)

    habit: Habit | None = Relationship(back_populates="entries")


# Properties to return via API, id is always required
class HabitEntryPublic(HabitEntryBase):
    id: uuid.UUID
    habit_id: uuid.UUID


# What the owner sends to check in: boolean habits send `done`; numeric
# habits send `value` (and `done` is derived from the habit's target).
class HabitCheckIn(SQLModel):
    done: bool | None = None
    value: float | None = None


# One entry in a habit's 7-day strip — a computed read model (like
# app.agents.core.overview), never stored.
class HabitDayPublic(SQLModel):
    date: date
    done: bool
    value: float | None


# A habit plus everything the UI needs to render it without a second
# request: today's entry, a short recent history, and current/best streaks.
# Streaks are computed on the fly from check-in history every time — never
# persisted (a Block 5 design decision: no denormalised streak columns to
# keep in sync).
class HabitWithProgressPublic(HabitPublic):
    today: HabitDayPublic | None
    recent_days: list[HabitDayPublic]
    current_streak: int
    best_streak: int


class HabitsWithProgressPublic(SQLModel):
    data: list[HabitWithProgressPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# Apple Health ingestion (docs/decisions/0017-apple-health-ingestion.md).
# Daily totals the owner's iOS Shortcut posts; no agent reads them yet.
HealthMetric = Literal[
    "steps",
    "active_energy_kcal",
    "exercise_minutes",
    "sleep_minutes",
    "resting_heart_rate",
    "hrv_ms",
]

# Plausible daily ranges: anything outside is a Shortcut mistake (wrong unit,
# a sum over weeks), rejected rather than stored.
HEALTH_METRIC_RANGES: dict[str, tuple[float, float]] = {
    "steps": (0, 150_000),
    "active_energy_kcal": (0, 10_000),
    "exercise_minutes": (0, 1_440),
    "sleep_minutes": (0, 1_440),
    "resting_heart_rate": (20, 250),
    "hrv_ms": (1, 500),
}


class HealthSample(SQLModel, table=True):
    """One metric's daily value from Apple Health. Private health data:
    never in logs, notifications or hosted models (architecture.md §5)."""

    __tablename__ = "health_sample"
    __table_args__ = (UniqueConstraint("metric", "day", "source"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    metric: str = Field(max_length=30, index=True)
    day: date = Field(index=True)
    value: float
    source: str = Field(default="apple_health", max_length=30)
    received_at: datetime = Field(default_factory=get_datetime_utc)


# Plain pydantic models (not SQLModel): request bodies that must reject
# unknown fields, which SQLModel's own config type doesn't allow here.
class HealthSampleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: HealthMetric
    day: date
    value: float

    @model_validator(mode="after")
    def _in_range(self) -> HealthSampleIn:
        low, high = HEALTH_METRIC_RANGES[self.metric]
        if not low <= self.value <= high:
            raise ValueError(f"{self.metric} must be between {low:g} and {high:g}")
        return self


class HealthIngestBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[HealthSampleIn] = PydanticField(min_length=1, max_length=500)


class HealthIngestResult(SQLModel):
    received: int
    stored: int
    updated: int


class HealthSamplePublic(SQLModel):
    metric: str
    day: date
    value: float
    received_at: datetime


class HealthSamplesPublic(SQLModel):
    data: list[HealthSamplePublic]
    count: int
