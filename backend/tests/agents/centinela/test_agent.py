import uuid
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import BaseModel
from sqlmodel import Session, col, delete, select

from app.agents.centinela import agent as centinela_module
from app.agents.centinela.agent import (
    PAUSED_BY_CENTINELA_KEY,
    PROPOSE_REENABLE,
    _execute_reenable,
)
from app.agents.core.llm import complete_llm_job, enqueue_llm_job
from app.agents.core.runner import run_agent
from app.agents.meteo import client as meteo_client
from app.agents.models import Agent, AgentRun, Approval, Notification, ProposedAction
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent
from tests.utils.open_meteo import RAW_FORECAST


class _JobPayload(BaseModel):
    action: str


# Far enough back that `most_recent_due_at` always finds a past occurrence
# regardless of the daily_at below.
LONG_AGO = get_datetime_utc() - timedelta(days=2)
ALWAYS_DUE_SCHEDULE = {"daily_at": "00:01"}

MADRID = ZoneInfo("Europe/Madrid")


def freeze_centinela_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Pin `run_centinela`'s own `now` to local noon (Europe/Madrid — the
    timezone `ALWAYS_DUE_SCHEDULE` and Meteo's real schedule both use) on
    today's real date, instead of letting it read the real wall clock, and
    return that `now` for tests that need a timestamp consistent with it.

    `most_recent_due_at` + a 60-minute grace period means a schedule due
    at "00:01 Europe/Madrid" (or Meteo's own "09:00 Europe/Madrid") only
    reads as stalled once that grace window has passed — so without this,
    any test relying on these agents being stalled fails for about an
    hour a day, around the scheduled time itself, regardless of the real
    date. This is exactly what made two of these tests fail in CI despite
    always passing locally: CI happened to run inside that window.
    """
    now = (
        get_datetime_utc()
        .astimezone(MADRID)
        .replace(hour=12, minute=0, second=0, microsecond=0)
    )
    monkeypatch.setattr(centinela_module, "get_datetime_utc", lambda: now)
    return now


def _quiet_every_other_scheduled_agent(
    db: Session, now: datetime, keep_ids: set[uuid.UUID]
) -> None:
    """Pushes every schedule-bearing agent not in `keep_ids` to "created
    just now", so `most_recent_due_at` finds nothing due yet and
    `check_agent_health` never calls it stalled (see `app.agents.core.
    health`'s own docstring: "bounded by created_at").

    Without this, a test that asserts an exact notification count for one
    deliberately-stalled agent is flaky: `db` is session-scoped and never
    rolled back between tests (ADR 0014, still not fully isolated — see
    `meteo_agent`'s own comment below), so whether the *other* real
    seeded agents (meteo, pat, florentino, mourinho, baymax) also read as
    stalled depends on the real wall-clock time CI happens to run at
    relative to their `daily_at` slot and `created_at` — and, if any of
    them is, Centinela's own playbook retriggers a real run of it
    (`_propose_playbook_action`), which can itself add further
    notifications nondeterministically. This is exactly what made
    `test_run_centinela_in_live_mode_flags_a_freshly_stalled_agent` flaky
    (found 2026-12-26): it occasionally saw 4 notifications instead of 1.
    """
    others = db.exec(select(Agent).where(col(Agent.schedule).is_not(None))).all()
    for other in others:
        if other.id in keep_ids:
            continue
        other.created_at = now
        db.add(other)
    db.commit()


@pytest.fixture
def centinela_agent(db: Session) -> Agent:
    # Seeded once per test session by init_db (app.agents.core.seed);
    # reset its status *and* mode so tests don't depend on run order.
    # Missing the `mode` reset is exactly what made
    # `test_run_centinela_in_dry_run_still_reports_but_never_notifies`
    # flaky under random test order (found 2026-12-26): an earlier test
    # that flips this same row to "live" and never flips it back (most
    # of them do, deliberately, to exercise live-mode behaviour) would
    # otherwise leak into this one via the shared, unrolled-back session
    # `db`, and a dry-run test run with mode="live" sends real
    # notifications instead of simulating them.
    agent = db.exec(select(Agent).where(Agent.slug == "centinela")).one()
    agent.status = "idle"
    agent.mode = "dry_run"
    db.add(agent)
    # Same reason as `meteo_agent` below: an earlier test's own Centinela
    # run (and the `retrigger_schedule` proposals it logged) would
    # otherwise leak into this one via the shared, unrolled-back session
    # `db` — in particular, the once-per-day retrigger cap
    # (`retrigger_proposed_today`) would see it as already used today.
    db.execute(delete(AgentRun).where(col(AgentRun.agent_id) == agent.id))
    db.commit()
    db.refresh(agent)
    return agent


@pytest.fixture
def meteo_agent(db: Session) -> Agent:
    agent = db.exec(select(Agent).where(Agent.slug == "meteo")).one()
    agent.status = "idle"
    agent.mode = "live"
    # Pushed back so it reads as genuinely overdue (see `LONG_AGO` above) —
    # the real seeded row is created at session start, which is almost
    # never due yet by itself (see `most_recent_due_at`'s `created_at`
    # bound), and these tests need it due on purpose.
    agent.created_at = LONG_AGO
    db.add(agent)
    # `db` is session-scoped (shared, unrolled-back, across this whole
    # test file — test database isolation is still deferred): an
    # earlier test's real Meteo run would otherwise leak in and decide
    # whether it still reads as stalled here.
    db.execute(delete(AgentRun).where(col(AgentRun.agent_id) == agent.id))
    db.commit()
    db.refresh(agent)
    return agent


def test_run_centinela_in_dry_run_still_reports_but_never_notifies(
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = freeze_centinela_now(monkeypatch)
    stalled_agent = create_test_agent(
        db, schedule=ALWAYS_DUE_SCHEDULE, created_at=LONG_AGO
    )
    _quiet_every_other_scheduled_agent(
        db, now, keep_ids={centinela_agent.id, stalled_agent.id}
    )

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
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    stalled_agent = create_test_agent(
        db, schedule=ALWAYS_DUE_SCHEDULE, created_at=LONG_AGO
    )
    _quiet_every_other_scheduled_agent(
        db, now, keep_ids={centinela_agent.id, stalled_agent.id}
    )

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    stalled_slugs = [entry["slug"] for entry in run.output["stalled"]]
    assert stalled_agent.slug in stalled_slugs

    # `stalled_agent` has no registered handler, so its own retrigger
    # attempt fails with `AgentNotRegisteredError` and sends no
    # notification of its own (see `_propose_playbook_action`) — only the
    # combined "Notify stalled agents" step does.
    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    assert len(notifications) == 1
    assert stalled_agent.name in notifications[0].body


def test_run_centinela_delays_notifying_per_an_agent_notify_after_minutes(
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A higher `notify_after_minutes` (Meteo's own, see
    # docs/agents/centinela.md) raises the bar for the *notification*
    # only — the agent still shows up in the report's own "stalled" list
    # straight away, at the usual 60-minute grace.
    freeze_centinela_now(monkeypatch)  # noon, Europe/Madrid
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    quiet_agent = create_test_agent(
        db,
        schedule={"daily_at": "09:00", "timezone": "Europe/Madrid"},
        config={"notify_after_minutes": 720},  # 12h — only 3h have passed
        created_at=LONG_AGO,
    )

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    stalled_slugs = [entry["slug"] for entry in run.output["stalled"]]
    assert quiet_agent.slug in stalled_slugs

    # Other agents created by earlier tests in this session-scoped `db`
    # (ADR 0014) may still be genuinely stalled and notify-worthy too —
    # only `quiet_agent` itself must be absent from every notification.
    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    assert all(quiet_agent.name not in n.body for n in notifications)


def test_run_centinela_does_not_flag_a_recently_run_agent(
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    frozen_now = freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    healthy_agent = create_test_agent(
        db, schedule=ALWAYS_DUE_SCHEDULE, created_at=LONG_AGO
    )
    db.add(
        AgentRun(
            agent_id=healthy_agent.id,
            trigger="schedule",
            status="succeeded",
            # Relative to the same frozen `now` Centinela itself will see,
            # not a fresh real-wall-clock call — otherwise this is exactly
            # as time-of-day-flaky as the bug this file is fixing.
            finished_at=frozen_now - timedelta(hours=1),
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


def _offline_notifications(db: Session, run_id: uuid.UUID) -> list[Notification]:
    return [
        n
        for n in db.exec(
            select(Notification).where(Notification.run_id == run_id)
        ).all()
        if "worker" in n.body.lower()
    ]


def test_run_centinela_does_not_flag_an_idle_queue_as_offline(
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing queued (the owner's PC simply being off) never trips this —
    only an actual backlog does."""
    freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    assert run.output["local_worker"]["offline"] is False
    assert _offline_notifications(db, run.id) == []


def test_run_centinela_local_worker_offline_notifies_once_per_episode(
    db: Session, centinela_agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    frozen_now = freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    job_run = AgentRun(agent_id=centinela_agent.id, trigger="manual")
    db.add(job_run)
    db.commit()
    db.refresh(job_run)
    job = enqueue_llm_job(db, centinela_agent, job_run, "prompt", _JobPayload)

    try:
        # 17h: under the (default 18h) threshold — no alert yet.
        job.created_at = frozen_now - timedelta(hours=17)
        db.add(job)
        db.commit()
        run1 = run_agent(db, centinela_agent, trigger="manual")
        assert run1.output is not None
        assert run1.output["local_worker"]["offline"] is False
        assert _offline_notifications(db, run1.id) == []

        # 19h: past the threshold — exactly one alert.
        job.created_at = frozen_now - timedelta(hours=19)
        db.add(job)
        db.commit()
        run2 = run_agent(db, centinela_agent, trigger="manual")
        assert run2.output is not None
        assert run2.output["local_worker"]["offline"] is True
        assert len(_offline_notifications(db, run2.id)) == 1

        # Still pending next run, same job: no second alert.
        run3 = run_agent(db, centinela_agent, trigger="manual")
        assert run3.output is not None
        assert run3.output["local_worker"]["offline"] is True
        assert _offline_notifications(db, run3.id) == []

        # The worker picks it up: the episode is resolved.
        complete_llm_job(db, job, result={"action": "pause"})
        run4 = run_agent(db, centinela_agent, trigger="manual")
        assert run4.output is not None
        assert run4.output["local_worker"]["offline"] is False
        assert _offline_notifications(db, run4.id) == []
    finally:
        if job.status == "pending":
            # `db` is session-scoped: never leave this backdated job
            # "pending" for a later test file's own check to trip over.
            complete_llm_job(db, job, result={"action": "pause"})


def test_run_centinela_retriggers_a_stalled_registered_agent(
    db: Session,
    centinela_agent: Agent,
    meteo_agent: Agent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    with patch.object(meteo_client, "_request", return_value=RAW_FORECAST):
        run = run_agent(db, centinela_agent, trigger="manual")

    assert run.status == "succeeded"
    assert run.output is not None
    playbook_actions = run.output["playbook_actions"]
    meteo_action = next(
        a for a in playbook_actions if a["agent_id"] == str(meteo_agent.id)
    )
    assert meteo_action["action"] == "retrigger_schedule"
    assert meteo_action["skipped_reason"] is None

    # The retrigger really ran Meteo, as a stand-in for its missed
    # scheduled run — not a one-off event — so this is exactly what
    # `app.agents.core.health.last_successful_schedule_run` looks for,
    # and Meteo stops reading as stalled without Centinela's report
    # having to say so itself.
    meteo_runs = db.exec(
        select(AgentRun)
        .where(col(AgentRun.agent_id) == meteo_agent.id)
        .order_by(col(AgentRun.started_at).desc())
    ).all()
    assert len(meteo_runs) == 1
    assert meteo_runs[0].trigger == "schedule"
    assert meteo_runs[0].status == "succeeded"

    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    retrigger_notifications = [
        n for n in notifications if n.title == "Centinela: retrigger_schedule"
    ]
    assert len(retrigger_notifications) == 1
    assert "Meteo" in retrigger_notifications[0].body


def test_run_centinela_does_not_retrigger_the_same_agent_twice_in_one_day(
    db: Session,
    centinela_agent: Agent,
    meteo_agent: Agent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_centinela_now(monkeypatch)
    centinela_agent.mode = "live"
    db.add(centinela_agent)
    db.commit()

    with patch.object(meteo_client, "_request", side_effect=httpx.HTTPError("boom")):
        first_run = run_agent(db, centinela_agent, trigger="manual")
        second_run = run_agent(db, centinela_agent, trigger="manual")

    first_action = next(
        a
        for a in first_run.output["playbook_actions"]
        if a["agent_id"] == str(meteo_agent.id)
    )
    assert first_action["action"] == "retrigger_schedule"

    second_action = next(
        (
            a
            for a in second_run.output["playbook_actions"]
            if a["agent_id"] == str(meteo_agent.id)
        ),
        None,
    )
    assert second_action is None  # capped — Meteo is still stalled, but not retried

    # Exactly one retrigger attempt against Meteo happened, not two.
    meteo_runs = db.exec(
        select(AgentRun).where(col(AgentRun.agent_id) == meteo_agent.id)
    ).all()
    assert len(meteo_runs) == 1
    assert meteo_runs[0].status == "failed"

    # Both runs still report Meteo as stalled, and both still notify about
    # it via the combined step — the cap only stops the retrigger itself.
    for run in (first_run, second_run):
        stalled_slugs = [entry["slug"] for entry in run.output["stalled"]]
        assert "meteo" in stalled_slugs


def test_execute_reenable_raises_a_clear_error_when_payload_lacks_agent_id(
    db: Session,
) -> None:
    """A corrupted or manually `edited_payload` approval missing
    `agent_id` must raise a `ValueError` (which the approvals route maps
    to a 422), not a bare `KeyError` that surfaces as an unhandled 500."""
    centinela = create_test_agent(db, autonomy={PROPOSE_REENABLE: 3})
    run = AgentRun(agent_id=centinela.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    proposed_action = ProposedAction(
        run_id=run.id,
        action_type=PROPOSE_REENABLE,
        autonomy_level=3,
        decision="pending_approval",
        payload={},
    )
    db.add(proposed_action)
    db.commit()
    db.refresh(proposed_action)

    with pytest.raises(ValueError, match="agent_id"):
        _execute_reenable(db, centinela, run, proposed_action)


def test_propose_reenable_declares_a_payload_schema_for_editing() -> None:
    from app.agents.centinela.agent import PROPOSE_REENABLE
    from app.agents.core.executors import get_payload_schema

    schema = get_payload_schema(PROPOSE_REENABLE)

    assert schema is not None
    assert schema["required"] == ["agent_id"]
    assert schema["properties"]["agent_id"]["format"] == "uuid"


def _propose_reenable_for(
    db: Session, target_id: uuid.UUID
) -> tuple[Agent, AgentRun, ProposedAction, Approval]:
    from app.agents.core.rules import propose_action

    centinela = create_test_agent(db, mode="live", autonomy={PROPOSE_REENABLE: 3})
    run = AgentRun(agent_id=centinela.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    gate = propose_action(
        db,
        centinela,
        run,
        PROPOSE_REENABLE,
        "re-enable",
        payload={"agent_id": str(target_id)},
    )
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == gate.proposed_action.id)
    ).one()
    return centinela, run, gate.proposed_action, approval


def test_approving_a_reenable_whose_target_was_deleted_ends_as_failed(
    db: Session,
) -> None:
    from app.agents.core.approvals import (
        ApprovalExecutionFailedError,
        decide_approval,
    )

    centinela, run, action, approval = _propose_reenable_for(db, uuid.uuid4())

    with pytest.raises(ApprovalExecutionFailedError):
        decide_approval(db, approval, action, centinela, run, decision="approved")

    db.refresh(approval)
    db.refresh(action)
    assert approval.status == "failed"
    assert action.error is not None and "no longer exists" in action.error


def test_approving_a_reenable_for_an_agent_resumed_by_hand_ends_as_failed(
    db: Session,
) -> None:
    from app.agents.core.approvals import (
        ApprovalExecutionFailedError,
        decide_approval,
    )

    target = create_test_agent(db)  # not paused by Centinela
    centinela, run, action, approval = _propose_reenable_for(db, target.id)

    with pytest.raises(ApprovalExecutionFailedError):
        decide_approval(db, approval, action, centinela, run, decision="approved")

    db.refresh(approval)
    assert approval.status == "failed"


def test_approving_a_reenable_resumes_an_agent_paused_by_centinela(
    db: Session,
) -> None:
    from app.agents.core.approvals import decide_approval

    target = create_test_agent(db)
    target.status = "paused"
    target.config = {PAUSED_BY_CENTINELA_KEY: True}
    db.add(target)
    db.commit()
    centinela, run, action, approval = _propose_reenable_for(db, target.id)

    decide_approval(db, approval, action, centinela, run, decision="approved")

    db.refresh(target)
    assert approval.status == "approved"
    assert target.status == "idle"
    assert PAUSED_BY_CENTINELA_KEY not in target.config


def test_a_reenable_approval_notification_is_public() -> None:
    from app.agents.core.executors import get_action_sensitivity

    assert get_action_sensitivity(PROPOSE_REENABLE) == "public"
