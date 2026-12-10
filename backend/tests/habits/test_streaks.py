import uuid
from datetime import date, timedelta

from app.habits.streaks import compute_streaks, recent_days
from app.models import HabitEntry

TODAY = date(2026, 12, 10)


def _entry(days_ago: int, done: bool, value: float | None = None) -> HabitEntry:
    return HabitEntry(
        habit_id=uuid.uuid4(),
        date=TODAY - timedelta(days=days_ago),
        done=done,
        value=value,
    )


def test_compute_streaks_empty_history() -> None:
    assert compute_streaks([], TODAY) == (0, 0)


def test_compute_streaks_current_counts_back_from_today() -> None:
    entries = [_entry(0, True), _entry(1, True), _entry(2, True), _entry(3, False)]

    current, best = compute_streaks(entries, TODAY)

    assert current == 3
    assert best == 3


def test_compute_streaks_current_counts_back_from_yesterday_when_today_not_done() -> (
    None
):
    entries = [_entry(1, True), _entry(2, True)]

    current, best = compute_streaks(entries, TODAY)

    assert current == 2


def test_compute_streaks_breaks_on_gap() -> None:
    entries = [_entry(0, True), _entry(2, True), _entry(3, True)]

    current, best = compute_streaks(entries, TODAY)

    assert current == 1  # today, isolated
    assert best == 2  # days -2 and -3


def test_compute_streaks_best_can_be_longer_than_current() -> None:
    entries = [
        _entry(0, False),
        _entry(5, True),
        _entry(6, True),
        _entry(7, True),
        _entry(8, True),
    ]

    current, best = compute_streaks(entries, TODAY)

    assert current == 0
    assert best == 4


def test_recent_days_fills_missing_days_as_not_done() -> None:
    entries = [_entry(0, True, value=1.0)]

    days = recent_days(entries, TODAY, days=3)

    assert [day.date for day in days] == [
        TODAY - timedelta(days=2),
        TODAY - timedelta(days=1),
        TODAY,
    ]
    assert days[-1].done is True
    assert days[-1].value == 1.0
    assert days[0].done is False
    assert days[0].value is None
