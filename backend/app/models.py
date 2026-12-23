import uuid
from datetime import UTC, date, datetime

from pydantic import EmailStr, model_validator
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


# Shared properties
class TaskBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = Field(default=None)
    is_completed: bool = False


# Properties to receive on task creation
class TaskCreate(TaskBase):
    pass


# Properties to receive on task update
class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = Field(default=None)
    is_completed: bool | None = None


# Database model, database table inferred from class name
class Task(TaskBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="tasks")


# Properties to return via API, id is always required
class TaskPublic(TaskBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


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
