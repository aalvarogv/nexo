"""Extra post candidates beyond the owner's check-in answers: recently
completed tasks and notable habit streaks (docs/agents/mourinho.md
"Inputs"). Each is used for at most one post, tracked in `post_source` —
Task and Habit are shared domain models, not Mourinho's own, so they
don't carry a `used_in_slot_id` column the way `CheckinAnswer` does."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlmodel import Session, col, select

from app.agents.models import PostSource
from app.habits.streaks import compute_streaks
from app.models import Habit, Task

TASK_WINDOW_DAYS = 14
MIN_STREAK_FOR_A_POST = 7


@dataclass
class Candidate:
    source: str  # "task" | "habit_streak"
    # Stored in post_source, so a habit's key is per ISO week: a fresh
    # streak can be a source again later, unlike a task (used once, ever).
    dedup_key: str
    # The underlying row's id — always a real uuid, unlike dedup_key —
    # for ContentSlot.source_ref.
    ref: uuid.UUID
    topic: str
    format: str
    text: str


def used_source_ids(session: Session, source_type: str) -> set[str]:
    return set(
        session.exec(
            select(PostSource.source_id).where(PostSource.source_type == source_type)
        ).all()
    )


def task_candidates(session: Session, today: date) -> list[Candidate]:
    used = used_source_ids(session, "task")
    cutoff = datetime.combine(today - timedelta(days=TASK_WINDOW_DAYS), time.min, UTC)
    tasks = session.exec(
        select(Task)
        .where(
            Task.is_completed,
            col(Task.completed_at).is_not(None),
            col(Task.completed_at) >= cutoff,
        )
        .order_by(col(Task.completed_at))
    ).all()
    return [
        Candidate(
            source="task",
            dedup_key=str(t.id),
            ref=t.id,
            topic=f"Finished: {t.title[:80]}",
            format="win",
            text=t.title + (f". {t.description}" if t.description else ""),
        )
        for t in tasks
        if str(t.id) not in used
    ]


def _week_key(habit_id: object, today: date) -> str:
    iso = today.isocalendar()
    return f"{habit_id}:{iso.year}-W{iso.week:02d}"


def habit_candidates(session: Session, today: date) -> list[Candidate]:
    used = used_source_ids(session, "habit_streak")
    candidates = []
    habits = session.exec(select(Habit).where(col(Habit.is_archived).is_(False))).all()
    for habit in habits:
        key = _week_key(habit.id, today)
        if key in used:
            continue
        current, _best = compute_streaks(habit.entries, today)
        if current >= MIN_STREAK_FOR_A_POST:
            candidates.append(
                Candidate(
                    source="habit_streak",
                    dedup_key=key,
                    ref=habit.id,
                    topic=f"{current}-day streak: {habit.name}"[:255],
                    format="win",
                    text=f"{current} days in a row on {habit.name}.",
                )
            )
    return candidates
