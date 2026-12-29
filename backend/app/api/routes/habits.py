import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.habits.streaks import RECENT_DAYS, compute_streaks, recent_days
from app.models import (
    Habit,
    HabitCheckIn,
    HabitCreate,
    HabitEntry,
    HabitPublic,
    HabitsWithProgressPublic,
    HabitUpdate,
    HabitWithProgressPublic,
    Message,
    get_datetime_utc,
    validate_habit_fields,
)

router = APIRouter(prefix="/habits", tags=["habits"])


def _with_progress(
    habit: Habit, today: date, history_days: int
) -> HabitWithProgressPublic:
    days = recent_days(habit.entries, today, history_days)
    today_entry = next((day for day in days if day.date == today), None)
    current_streak, best_streak = compute_streaks(habit.entries, today)
    return HabitWithProgressPublic(
        **HabitPublic.model_validate(habit).model_dump(),
        today=today_entry,
        recent_days=days,
        current_streak=current_streak,
        best_streak=best_streak,
    )


@router.get("/", response_model=HabitsWithProgressPublic)
def read_habits(
    session: SessionDep,
    current_user: CurrentUser,
    days: int = Query(default=RECENT_DAYS, ge=1, le=90),
) -> Any:
    """
    Retrieve habits, each with today's entry, a history of `days` days
    (default 7, for Today's week strip; Health's read-only history asks
    for 28) and streaks, which always look at full entry history
    regardless of `days`.
    """
    if current_user.is_superuser:
        statement = select(Habit).order_by(col(Habit.created_at))
    else:
        statement = (
            select(Habit)
            .where(Habit.owner_id == current_user.id)
            .order_by(col(Habit.created_at))
        )
    habits = session.exec(statement).all()
    today = get_datetime_utc().date()
    data = [_with_progress(habit, today, days) for habit in habits]
    return HabitsWithProgressPublic(data=data, count=len(data))


@router.post("/", response_model=HabitPublic)
def create_habit(
    *, session: SessionDep, current_user: CurrentUser, habit_in: HabitCreate
) -> Any:
    """
    Create a new habit.
    """
    habit = Habit.model_validate(habit_in, update={"owner_id": current_user.id})
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


@router.patch("/{id}", response_model=HabitPublic)
def update_habit(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    habit_in: HabitUpdate,
) -> Any:
    """
    Update a habit.
    """
    habit = session.get(Habit, id)
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")
    if not current_user.is_superuser and (habit.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")

    update_dict = habit_in.model_dump(exclude_unset=True)
    try:
        validate_habit_fields(
            habit.type,
            update_dict.get("target", habit.target),
            update_dict.get("unit", habit.unit),
            update_dict.get("auto_fill_source", habit.auto_fill_source),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    habit.sqlmodel_update(update_dict)
    session.add(habit)
    session.commit()
    session.refresh(habit)
    return habit


@router.delete("/{id}")
def delete_habit(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Delete a habit.
    """
    habit = session.get(Habit, id)
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")
    if not current_user.is_superuser and (habit.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    session.delete(habit)
    session.commit()
    return Message(message="Habit deleted successfully")


@router.post("/{id}/check-in", response_model=HabitWithProgressPublic)
def check_in_habit(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    check_in: HabitCheckIn,
) -> Any:
    """
    Record today's check-in for a habit (create or overwrite the day).
    """
    habit = session.get(Habit, id)
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")
    if not current_user.is_superuser and (habit.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")

    if habit.type == "boolean":
        if check_in.done is None:
            raise HTTPException(status_code=422, detail="boolean habits require 'done'")
        done, value = check_in.done, None
    else:
        if check_in.value is None:
            raise HTTPException(
                status_code=422, detail="numeric habits require 'value'"
            )
        assert habit.target is not None  # enforced by validate_habit_fields
        done, value = check_in.value >= habit.target, check_in.value

    today = get_datetime_utc().date()
    entry = session.exec(
        select(HabitEntry).where(
            HabitEntry.habit_id == habit.id, HabitEntry.date == today
        )
    ).first()
    if entry is None:
        session.add(HabitEntry(habit_id=habit.id, date=today, done=done, value=value))
    else:
        entry.done, entry.value = done, value
        session.add(entry)
    session.commit()
    session.refresh(habit)
    return _with_progress(habit, today, RECENT_DAYS)
