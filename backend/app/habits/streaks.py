from datetime import date, timedelta

from app.models import HabitDayPublic, HabitEntry

RECENT_DAYS = 7


def compute_streaks(entries: list[HabitEntry], today: date) -> tuple[int, int]:
    """Current and best streaks of consecutive done days.

    `current` counts back from today if today is already done, otherwise
    from yesterday — a still-open streak shouldn't read as broken just
    because today hasn't been checked in yet. `best` is the longest run of
    consecutive done days anywhere in `entries`.
    """
    done_dates = sorted({entry.date for entry in entries if entry.done})
    if not done_dates:
        return 0, 0

    done_set = set(done_dates)
    best = 1
    run = 1
    for previous, current_date in zip(done_dates, done_dates[1:], strict=False):
        run = run + 1 if (current_date - previous).days == 1 else 1
        best = max(best, run)

    current = 0
    cursor = today if today in done_set else today - timedelta(days=1)
    while cursor in done_set:
        current += 1
        cursor -= timedelta(days=1)

    return current, best


def recent_days(
    entries: list[HabitEntry], today: date, days: int = RECENT_DAYS
) -> list[HabitDayPublic]:
    """The last `days` days, oldest first, one entry per day.

    A day with no `HabitEntry` row is reported as not done rather than
    omitted, so the UI can always draw a fixed-width strip.
    """
    by_date = {entry.date: entry for entry in entries}
    result: list[HabitDayPublic] = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        entry = by_date.get(day)
        result.append(
            HabitDayPublic(
                date=day,
                done=entry.done if entry else False,
                value=entry.value if entry else None,
            )
        )
    return result
