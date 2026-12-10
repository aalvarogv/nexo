from datetime import date

import pytest
from sqlmodel import Session, select

from app.agents.baymax.provider import MockGarminProvider
from app.agents.core.runner import run_agent
from app.agents.models import Agent, ProposedAction
from app.models import HabitEntry, get_datetime_utc
from tests.utils.habit import create_random_habit


@pytest.fixture
def baymax_agent(db: Session) -> Agent:
    # Seeded once per test session by init_db (app.agents.core.seed);
    # reset so tests don't depend on run order.
    agent = db.exec(select(Agent).where(Agent.slug == "baymax")).one()
    agent.status = "idle"
    agent.mode = "dry_run"
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def _today_entry(db: Session, habit_id, today: date) -> HabitEntry | None:
    db.expire_all()
    return db.exec(
        select(HabitEntry).where(
            HabitEntry.habit_id == habit_id, HabitEntry.date == today
        )
    ).first()


def test_run_baymax_in_dry_run_fetches_but_does_not_fill_habits(
    db: Session, baymax_agent: Agent
) -> None:
    habit = create_random_habit(
        db, type="numeric", target=1, unit="steps", auto_fill_source="steps"
    )

    run = run_agent(db, baymax_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    assert run.output["steps"] >= 0  # the fetch itself always runs (level 0)

    today = get_datetime_utc().date()
    assert _today_entry(db, habit.id, today) is None

    actions = db.exec(
        select(ProposedAction).where(ProposedAction.run_id == run.id)
    ).all()
    fill_action = next(a for a in actions if a.action_type == "fill_habit_entries")
    assert fill_action.decision == "simulated"
    assert fill_action.executed_at is None


def test_run_baymax_in_live_mode_fills_steps_habit(
    db: Session, baymax_agent: Agent
) -> None:
    baymax_agent.mode = "live"
    db.add(baymax_agent)
    db.commit()

    habit = create_random_habit(
        db, type="numeric", target=5000, unit="steps", auto_fill_source="steps"
    )
    today = get_datetime_utc().date()
    expected = MockGarminProvider().fetch_daily_summary(today)

    run_agent(db, baymax_agent, trigger="manual")

    entry = _today_entry(db, habit.id, today)
    assert entry is not None
    assert entry.value == expected.steps
    assert entry.done == (expected.steps >= 5000)


def test_run_baymax_in_live_mode_fills_workout_habit(
    db: Session, baymax_agent: Agent
) -> None:
    baymax_agent.mode = "live"
    db.add(baymax_agent)
    db.commit()

    habit = create_random_habit(db, type="boolean", auto_fill_source="workout")
    today = get_datetime_utc().date()
    expected = MockGarminProvider().fetch_daily_summary(today)

    run_agent(db, baymax_agent, trigger="manual")

    entry = _today_entry(db, habit.id, today)
    assert entry is not None
    assert entry.value is None
    assert entry.done == expected.workout_logged


def test_run_baymax_in_live_mode_leaves_manual_habits_untouched(
    db: Session, baymax_agent: Agent
) -> None:
    baymax_agent.mode = "live"
    db.add(baymax_agent)
    db.commit()

    habit = create_random_habit(db, type="boolean", auto_fill_source=None)
    today = get_datetime_utc().date()

    run_agent(db, baymax_agent, trigger="manual")

    assert _today_entry(db, habit.id, today) is None


def test_run_baymax_is_idempotent_for_the_same_day(
    db: Session, baymax_agent: Agent
) -> None:
    baymax_agent.mode = "live"
    db.add(baymax_agent)
    db.commit()

    habit = create_random_habit(
        db, type="numeric", target=5000, unit="steps", auto_fill_source="steps"
    )
    today = get_datetime_utc().date()

    run_agent(db, baymax_agent, trigger="manual")
    baymax_agent.status = "idle"
    db.add(baymax_agent)
    db.commit()
    run_agent(db, baymax_agent, trigger="manual")

    db.expire_all()
    entries = db.exec(
        select(HabitEntry).where(
            HabitEntry.habit_id == habit.id, HabitEntry.date == today
        )
    ).all()
    assert len(entries) == 1
