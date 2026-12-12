from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.stats import build_agent_stats, period_start
from app.agents.models import AgentRun, LlmCall, ProposedAction
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _now() -> datetime:
    return datetime(2026, 12, 10, 12, 0, tzinfo=MADRID)


def test_period_start_subtracts_days() -> None:
    now = _now()
    assert period_start(now, 7) == now - timedelta(days=7)


def test_stats_with_no_runs_in_period(db: Session) -> None:
    agent = create_test_agent(db)
    db.refresh(agent, attribute_names=["department"])

    stats = build_agent_stats(db, agent, period_start(_now(), 7), _now())

    assert stats.runs_count == 0
    assert stats.success_rate is None
    assert stats.avg_duration_seconds is None
    assert stats.rejection_rate is None
    assert stats.input_tokens == 0
    assert stats.output_tokens == 0


def test_stats_computes_success_rate_and_duration(db: Session) -> None:
    agent = create_test_agent(db)
    now = _now()
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="succeeded",
            started_at=now - timedelta(hours=1, seconds=30),
            finished_at=now - timedelta(hours=1),
        )
    )
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="failed",
            started_at=now - timedelta(hours=2, seconds=10),
            finished_at=now - timedelta(hours=2),
        )
    )
    db.commit()

    stats = build_agent_stats(db, agent, period_start(now, 7), now)

    assert stats.runs_count == 2
    assert stats.success_rate == 0.5
    assert stats.avg_duration_seconds == 20.0


def test_stats_excludes_runs_outside_the_period(db: Session) -> None:
    agent = create_test_agent(db)
    now = _now()
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="manual",
            status="succeeded",
            started_at=now - timedelta(days=8),
            finished_at=now - timedelta(days=8),
        )
    )
    db.commit()

    stats = build_agent_stats(db, agent, period_start(now, 7), now)

    assert stats.runs_count == 0


def test_stats_computes_rejection_rate_and_token_usage(db: Session) -> None:
    agent = create_test_agent(db)
    now = _now()
    run = AgentRun(
        agent_id=agent.id,
        trigger="manual",
        status="succeeded",
        started_at=now - timedelta(minutes=5),
        finished_at=now - timedelta(minutes=4),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    db.add(
        ProposedAction(
            run_id=run.id, action_type="a", autonomy_level=1, decision="executed"
        )
    )
    db.add(
        ProposedAction(
            run_id=run.id, action_type="b", autonomy_level=4, decision="denied"
        )
    )
    db.add(
        LlmCall(
            run_id=run.id,
            provider="anthropic",
            model="test-model",
            input_tokens=100,
            output_tokens=20,
            latency_ms=500,
        )
    )
    db.commit()

    stats = build_agent_stats(db, agent, period_start(now, 7), now)

    assert stats.executed_actions_count == 1
    assert stats.denied_actions_count == 1
    assert stats.rejection_rate == 0.5
    assert stats.input_tokens == 100
    assert stats.output_tokens == 20


def test_stats_reports_is_stalled_for_an_overdue_schedule(db: Session) -> None:
    agent = create_test_agent(
        db, schedule={"daily_at": "09:00"}, created_at=_now() - timedelta(days=60)
    )

    stats = build_agent_stats(db, agent, period_start(_now(), 7), _now())

    assert stats.is_stalled is True


def test_stats_is_not_stalled_without_a_schedule(db: Session) -> None:
    agent = create_test_agent(db, schedule=None)

    stats = build_agent_stats(db, agent, period_start(_now(), 7), _now())

    assert stats.is_stalled is False
