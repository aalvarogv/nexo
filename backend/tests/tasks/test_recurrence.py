from datetime import date

from app.tasks.recurrence import MAX_INSTANCES, recurrence_dates

# Thursday 24 December 2026.
START = date(2026, 12, 24)


def test_daily_bounded_by_end_count() -> None:
    dates = recurrence_dates(START, "daily", None, None, 5)

    assert dates == [START.replace(day=d) for d in range(24, 29)]


def test_daily_bounded_by_end_date() -> None:
    dates = recurrence_dates(START, "daily", None, date(2026, 12, 26), None)

    assert dates == [date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 26)]


def test_weekly_starts_on_the_first_matching_weekday_on_or_after_start() -> None:
    # START is a Thursday; "mon" isn't due until the following Monday.
    dates = recurrence_dates(START, "weekly", "mon", None, 2)

    assert dates == [date(2026, 12, 28), date(2027, 1, 4)]


def test_weekly_includes_start_itself_when_it_matches() -> None:
    # START (Thu 24 Dec) is itself in the chosen weekday set.
    dates = recurrence_dates(START, "weekly", "mon,thu", None, 2)

    assert dates == [date(2026, 12, 24), date(2026, 12, 28)]


def test_weekly_with_several_weekdays_bounded_by_end_date() -> None:
    dates = recurrence_dates(START, "weekly", "mon,wed,fri", date(2027, 1, 4), None)

    assert dates == [
        date(2026, 12, 25),  # Fri
        date(2026, 12, 28),  # Mon
        date(2026, 12, 30),  # Wed
        date(2027, 1, 1),  # Fri
        date(2027, 1, 4),  # Mon
    ]


def test_end_date_alone_is_capped_at_max_instances_plus_one() -> None:
    # A daily series with no end_count and an end_date far enough out to
    # exceed MAX_INSTANCES stops one past the cap — app.crud treats that
    # extra date as the signal to reject the request outright.
    far_out = date(START.year + 2, START.month, START.day)

    dates = recurrence_dates(START, "daily", None, far_out, None)

    assert len(dates) == MAX_INSTANCES + 1
