from collections.abc import Generator
from datetime import date, timedelta

import pytest
from sqlmodel import Session, delete, select

from app.agents.models import ContentSlot, PostSource
from app.agents.mourinho.sources import (
    MIN_STREAK_FOR_A_POST,
    habit_candidates,
    task_candidates,
)
from app.models import Habit, HabitEntry, Task, User, get_datetime_utc


@pytest.fixture(autouse=True)
def _clear(db: Session) -> Generator[None]:
    yield
    for table in (PostSource, ContentSlot, HabitEntry, Habit, Task):
        db.exec(delete(table))  # type: ignore[call-overload]
    db.commit()


@pytest.fixture
def owner(db: Session) -> User:
    return db.exec(select(User).where(User.is_superuser)).first()  # type: ignore[return-value]


def _task(db: Session, owner: User, title: str, completed_at=None) -> Task:
    task = Task(
        title=title,
        owner_id=owner.id,
        is_completed=completed_at is not None,
        completed_at=completed_at,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _habit(
    db: Session,
    owner: User,
    name: str,
    streak_days: int,
    archived: bool = False,
    end: date | None = None,
) -> Habit:
    habit = Habit(name=name, type="boolean", owner_id=owner.id, is_archived=archived)
    db.add(habit)
    db.commit()
    end = end or get_datetime_utc().date()
    for offset in range(streak_days):
        db.add(
            HabitEntry(habit_id=habit.id, date=end - timedelta(days=offset), done=True)
        )
    db.commit()
    db.refresh(habit)
    return habit


def test_a_recently_completed_task_is_a_candidate(db: Session, owner: User) -> None:
    today = get_datetime_utc().date()
    _task(db, owner, "Ship the tracker", completed_at=get_datetime_utc())

    candidates = task_candidates(db, today)

    assert [c.topic for c in candidates] == ["Finished: Ship the tracker"]


def test_an_incomplete_or_old_task_is_not_a_candidate(db: Session, owner: User) -> None:
    today = get_datetime_utc().date()
    _task(db, owner, "Not done yet")
    _task(
        db, owner, "Done ages ago", completed_at=get_datetime_utc() - timedelta(days=30)
    )

    assert task_candidates(db, today) == []


def test_a_task_already_used_for_a_post_is_not_offered_again(
    db: Session, owner: User
) -> None:
    today = get_datetime_utc().date()
    task = _task(db, owner, "Ship the tracker", completed_at=get_datetime_utc())
    slot = ContentSlot(
        week_start=today,
        day=today,
        time="08:30",
        topic="t",
        format="win",
        source="task",
    )
    db.add(slot)
    db.commit()
    db.add(PostSource(source_type="task", source_id=str(task.id), slot_id=slot.id))
    db.commit()

    assert task_candidates(db, today) == []


def test_a_streak_at_or_above_the_threshold_is_a_candidate(
    db: Session, owner: User
) -> None:
    today = get_datetime_utc().date()
    _habit(db, owner, "Run", MIN_STREAK_FOR_A_POST)

    candidates = habit_candidates(db, today)

    assert (
        candidates and f"{MIN_STREAK_FOR_A_POST}-day streak: Run" == candidates[0].topic
    )


def test_a_short_streak_or_an_archived_habit_is_not_a_candidate(
    db: Session, owner: User
) -> None:
    today = get_datetime_utc().date()
    _habit(db, owner, "Short streak", MIN_STREAK_FOR_A_POST - 1)
    _habit(db, owner, "Archived", MIN_STREAK_FOR_A_POST, archived=True)

    assert habit_candidates(db, today) == []


def test_a_habit_used_this_week_is_not_offered_again_until_next_week(
    db: Session, owner: User
) -> None:
    today = get_datetime_utc().date()
    next_week = today + timedelta(days=7)
    # A streak long enough to still be current, both this week and next.
    habit = _habit(db, owner, "Run", MIN_STREAK_FOR_A_POST + 7, end=next_week)
    slot = ContentSlot(
        week_start=today,
        day=today,
        time="08:30",
        topic="t",
        format="win",
        source="habit_streak",
    )
    db.add(slot)
    db.commit()
    iso = today.isocalendar()
    dedup_key = f"{habit.id}:{iso.year}-W{iso.week:02d}"
    db.add(PostSource(source_type="habit_streak", source_id=dedup_key, slot_id=slot.id))
    db.commit()

    assert habit_candidates(db, today) == []
    assert habit_candidates(db, next_week) != []
