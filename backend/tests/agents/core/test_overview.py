from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.overview import build_overview
from app.agents.models import AgentRun, AgentRunStep
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _now() -> datetime:
    return datetime(2026, 12, 10, 12, 0, tzinfo=MADRID)


def test_overview_with_no_runs_at_all(db: Session) -> None:
    agent = create_test_agent(db)

    overview = build_overview(db, agent, now=_now())

    assert overview.current_step is None
    assert overview.last_run_at is None
    assert overview.last_run_status is None
    assert overview.success_rate_7d is None


def test_overview_reports_current_step_while_running(db: Session) -> None:
    agent = create_test_agent(db, status="running")
    run = AgentRun(agent_id=agent.id, trigger="manual", status="running")
    db.add(run)
    db.commit()
    db.refresh(run)
    db.add(AgentRunStep(run_id=run.id, name="Fetch forecast", status="running"))
    db.commit()

    overview = build_overview(db, agent, now=_now())

    assert overview.current_step == "Fetch forecast"


def test_overview_last_run_reflects_the_most_recent_run(db: Session) -> None:
    agent = create_test_agent(db)
    older = AgentRun(
        agent_id=agent.id,
        trigger="manual",
        status="succeeded",
        started_at=_now() - timedelta(hours=2),
        finished_at=_now() - timedelta(hours=2),
    )
    newer = AgentRun(
        agent_id=agent.id,
        trigger="manual",
        status="failed",
        started_at=_now() - timedelta(minutes=5),
        finished_at=_now() - timedelta(minutes=5),
    )
    db.add(older)
    db.add(newer)
    db.commit()

    overview = build_overview(db, agent, now=_now())

    assert overview.last_run_status == "failed"
    assert overview.last_run_at == newer.started_at


def test_overview_success_rate_7d_counts_succeeded_and_failed_only(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    now = _now()
    for status in ("succeeded", "succeeded", "failed"):
        db.add(
            AgentRun(
                agent_id=agent.id,
                trigger="schedule",
                status=status,
                started_at=now - timedelta(days=1),
                finished_at=now - timedelta(days=1),
            )
        )
    # Running (unfinished) and an 8-day-old run must not count.
    db.add(AgentRun(agent_id=agent.id, trigger="manual", status="running"))
    db.add(
        AgentRun(
            agent_id=agent.id,
            trigger="schedule",
            status="succeeded",
            started_at=now - timedelta(days=8),
            finished_at=now - timedelta(days=8),
        )
    )
    db.commit()

    overview = build_overview(db, agent, now=now)

    assert overview.success_rate_7d == 2 / 3
