from datetime import timedelta

import pytest
from sqlmodel import Session, select

from app.agents.core.runner import run_agent
from app.agents.models import Agent, AgentRun, Notification, ProposedAction
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


@pytest.fixture
def centinela_agent(db: Session) -> Agent:
    # Seeded once per test session by init_db (app.agents.core.seed);
    # reset its status so tests don't depend on run order.
    agent = db.exec(select(Agent).where(Agent.slug == "centinela")).one()
    agent.status = "idle"
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def test_run_centinela_in_dry_run_still_reports_but_never_notifies(
    db: Session, centinela_agent: Agent
) -> None:
    # The never-run test agent below guarantees at least one stalled agent,
    # regardless of what other tests have done to the shared seeded agents.
    create_test_agent(db, schedule={"daily_at": "09:00"})

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    # The report itself is always computed (level 0), dry-run or not — only
    # the notification is gated by mode, so the owner can see what
    # Centinela *would* flag before switching it to live.
    assert run.output is not None
    assert len(run.output["stalled"]) >= 1

    actions = db.exec(
        select(ProposedAction).where(ProposedAction.run_id == run.id)
    ).all()
    notify_actions = [a for a in actions if a.action_type == "notify_stalled_agents"]
    assert notify_actions
    assert all(a.decision == "simulated" for a in notify_actions)

    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    assert notifications == []


def test_run_centinela_in_live_mode_flags_a_freshly_stalled_agent(
    db: Session, centinela_agent: Agent
) -> None:
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    stalled_agent = create_test_agent(db, schedule={"daily_at": "09:00"})

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    stalled_slugs = [entry["slug"] for entry in run.output["stalled"]]
    assert stalled_agent.slug in stalled_slugs

    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    assert len(notifications) == 1
    assert stalled_agent.name in notifications[0].body


def test_run_centinela_does_not_flag_a_recently_run_agent(
    db: Session, centinela_agent: Agent
) -> None:
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    healthy_agent = create_test_agent(db, schedule={"daily_at": "09:00"})
    db.add(
        AgentRun(
            agent_id=healthy_agent.id,
            trigger="schedule",
            status="succeeded",
            finished_at=get_datetime_utc() - timedelta(hours=1),
        )
    )
    db.commit()

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    checked_slugs = [entry["slug"] for entry in run.output["checked"]]
    stalled_slugs = [entry["slug"] for entry in run.output["stalled"]]
    assert healthy_agent.slug in checked_slugs
    assert healthy_agent.slug not in stalled_slugs
