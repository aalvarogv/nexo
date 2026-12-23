from datetime import date

from sqlmodel import Session, col, select

from app.agents.baymax.provider import GarminDailySummary, MockGarminProvider
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.models import Agent, AgentRun
from app.models import Habit, HabitEntry, get_datetime_utc

# See docs/agents/baymax.md "Actions and autonomy": anything else (writing
# anywhere but a linked habit's own entry) falls back to forbidden (level 4)
# in the rules engine, by design.
FETCH_DAILY_SUMMARY = "fetch_daily_summary"
FILL_HABIT_ENTRIES = "fill_habit_entries"


def _fill_linked_habits(
    session: Session,
    habits: list[Habit],
    today: date,
    summary: GarminDailySummary,
) -> int:
    """Upserts today's `HabitEntry` for every habit linked to a Garmin
    metric. Idempotent: running twice the same day overwrites the same row
    rather than duplicating it (see architecture.md §3, "idempotent where
    possible").
    """
    filled = 0
    for habit in habits:
        value: float | None
        if habit.auto_fill_source == "workout":
            done, value = summary.workout_logged, None
        elif habit.auto_fill_source == "steps":
            value = float(summary.steps)
            assert habit.target is not None  # enforced by validate_habit_fields
            done = value >= habit.target
        elif habit.auto_fill_source == "sleep_hours":
            value = summary.sleep_hours
            assert habit.target is not None
            done = value >= habit.target
        else:
            continue

        entry = session.exec(
            select(HabitEntry).where(
                HabitEntry.habit_id == habit.id, HabitEntry.date == today
            )
        ).first()
        if entry is None:
            session.add(
                HabitEntry(habit_id=habit.id, date=today, done=done, value=value)
            )
        else:
            entry.done, entry.value = done, value
            session.add(entry)
        filled += 1
    return filled


@register_agent("baymax", data_sensitivity="private")
def run_baymax(step_logger: StepLogger, agent: Agent, run: AgentRun) -> AgentRunResult:
    session = step_logger.session
    today = get_datetime_utc().date()
    provider = MockGarminProvider()

    with step_logger.step("Fetch daily summary") as step:
        fetch_gate = propose_action(
            session,
            agent,
            run,
            FETCH_DAILY_SUMMARY,
            "Fetch today's sleep, steps and workout summary from Garmin",
        )
        summary = fetch_gate.execute(lambda: provider.fetch_daily_summary(today))
        # Level 0 (inform only), always executed regardless of mode — see
        # docs/agents/architecture.md §4 — so this never actually happens
        # in practice; it's here for the type checker.
        if summary is None:
            raise RuntimeError("fetch_daily_summary was not executed (unexpected)")
        step.detail = f"{summary.steps} steps, {summary.sleep_hours}h sleep"

    with step_logger.step("Fill linked habits") as step:
        habits = session.exec(
            select(Habit).where(col(Habit.auto_fill_source).is_not(None))
        ).all()
        fill_gate = propose_action(
            session,
            agent,
            run,
            FILL_HABIT_ENTRIES,
            f"Update today's entry for {len(habits)} linked habit(s)",
        )
        filled = fill_gate.execute(
            lambda: _fill_linked_habits(session, list(habits), today, summary)
        )
        step.detail = f"Filled {filled or 0} of {len(habits)} linked habit(s)"

    output = {
        "date": today.isoformat(),
        "steps": summary.steps,
        "sleep_hours": summary.sleep_hours,
        "workout_logged": summary.workout_logged,
        "linked_habits_filled": filled or 0,
    }
    summary_text = f"{summary.steps} steps, {summary.sleep_hours}h sleep"
    return AgentRunResult(summary=summary_text, output=output)
