from datetime import date, timedelta

from app.models import WEEKDAY_CODES

# A hard cap on how many instances one rule can generate when it's bounded
# only by end_date, independent of how far out that date is — guards
# against a typo'd far-future end_date (e.g. "until 31 jan 2099") silently
# creating thousands of rows. end_count can never exceed this on its own
# (app.models.TaskRecurrenceBase.end_count has its own le=366).
MAX_INSTANCES = 366


def recurrence_dates(
    start: date,
    frequency: str,
    weekdays: str | None,
    end_date: date | None,
    end_count: int | None,
) -> list[date]:
    """Every date one recurring task instance is due, `start` first.

    For "weekly", `start` itself is included only if it falls on one of
    `weekdays` — otherwise the series starts at the first matching weekday
    on or after it. Exactly one of `end_date`/`end_count` bounds the
    series (app.models.validate_task_recurrence enforces that already).

    When only `end_date` bounds it, the result is capped at MAX_INSTANCES
    + 1 dates — app.crud.create_recurring_tasks treats a result that long
    as "would exceed the cap" and rejects it outright, rather than
    silently creating a truncated series the owner never asked for.
    """
    if frequency == "weekly":
        wanted = set((weekdays or "").split(","))

        def matches(_date: date) -> bool:
            return WEEKDAY_CODES[_date.weekday()] in wanted
    else:

        def matches(_date: date) -> bool:
            return True

    limit = end_count if end_count is not None else MAX_INSTANCES + 1
    dates: list[date] = []
    cursor = start
    while end_date is None or cursor <= end_date:
        if matches(cursor):
            dates.append(cursor)
            if len(dates) >= limit:
                break
        cursor += timedelta(days=1)
    return dates
