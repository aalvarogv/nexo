import pytest
from sqlmodel import Session, select

from app.agents.core.errors import ActionPreconditionError
from app.agents.core.rules import UnknownAutonomyLevelError, propose_action
from app.agents.models import Agent, AgentRun, Approval, Notification, ProposedAction
from tests.utils.agent import create_test_agent


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


class _Recorder:
    """Tracks whether the gated callback actually ran."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return "did it"


@pytest.mark.parametrize("mode", ["dry_run", "live"])
def test_level_0_always_executes_regardless_of_mode(db: Session, mode: str) -> None:
    agent = create_test_agent(db, mode=mode, autonomy={"read": 0})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "read", "reading something")
    result = gate.execute(fn)

    assert fn.calls == 1
    assert result == "did it"
    assert gate.proposed_action.decision == "informed"
    assert gate.proposed_action.autonomy_level == 0
    assert gate.proposed_action.executed_at is not None


def test_level_1_dry_run_does_not_execute(db: Session) -> None:
    agent = create_test_agent(db, mode="dry_run", autonomy={"write": 1})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "write", "writing something")
    result = gate.execute(fn)

    assert fn.calls == 0
    assert result is None
    assert gate.proposed_action.decision == "simulated"
    assert gate.proposed_action.executed_at is None


def test_level_1_live_executes(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"write": 1})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "write", "writing something")
    result = gate.execute(fn)

    assert fn.calls == 1
    assert result == "did it"
    assert gate.proposed_action.decision == "executed"
    assert gate.proposed_action.executed_at is not None


def test_level_1_live_failure_marks_decision_failed_not_executed(db: Session) -> None:
    """A callback that raises must leave an honest audit trail: `decision`
    should read "failed" with the error, never "executed" for a side
    effect that never actually happened (e.g. Centinela's retrigger
    hitting `AgentNotRegisteredError` before `run_agent` does anything)."""
    agent = create_test_agent(db, mode="live", autonomy={"write": 1})
    run = _start_run(db, agent)

    def boom() -> str:
        raise RuntimeError("boom")

    gate = propose_action(db, agent, run, "write", "writing something")
    with pytest.raises(RuntimeError, match="boom"):
        gate.execute(boom)

    assert gate.proposed_action.decision == "failed"
    # An unexpected error is stored by type only; the detail is logged.
    assert gate.proposed_action.error == "RuntimeError — see server logs"
    assert gate.proposed_action.executed_at is None


def test_level_1_precondition_failure_keeps_its_own_message(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"write": 1})
    run = _start_run(db, agent)

    def refuse() -> str:
        raise ActionPreconditionError("the target was resumed by hand")

    gate = propose_action(db, agent, run, "write", "writing something")
    with pytest.raises(ActionPreconditionError):
        gate.execute(refuse)

    assert gate.proposed_action.error == "the target was resumed by hand"


def test_level_2_live_failure_does_not_notify(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"notify_action": 2})
    run = _start_run(db, agent)

    def boom() -> str:
        raise RuntimeError("boom")

    gate = propose_action(db, agent, run, "notify_action", "would notify")
    with pytest.raises(RuntimeError):
        gate.execute(boom)

    assert gate.proposed_action.decision == "failed"
    assert (
        db.exec(select(Notification).where(Notification.run_id == run.id)).first()
        is None
    )


def test_level_2_live_executes_and_notifies(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"notify_action": 2})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "notify_action", "did a notifiable thing")
    gate.execute(fn)

    assert fn.calls == 1
    notifications = db.exec(
        select(Notification).where(Notification.run_id == run.id)
    ).all()
    assert len(notifications) == 1
    assert notifications[0].sent_at is not None
    assert notifications[0].body == "did a notifiable thing"


def test_level_2_dry_run_does_not_execute_or_notify(db: Session) -> None:
    agent = create_test_agent(db, mode="dry_run", autonomy={"notify_action": 2})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "notify_action", "would notify")
    gate.execute(fn)

    assert fn.calls == 0
    assert (
        db.exec(select(Notification).where(Notification.run_id == run.id)).first()
        is None
    )


@pytest.mark.parametrize("mode", ["dry_run", "live"])
def test_forbidden_action_never_executes_regardless_of_mode(
    db: Session, mode: str
) -> None:
    """The level-4 guarantee: whatever proposed this action — deterministic
    code here, a model call once agents use one — the gate is what decides,
    and it never runs the callback for a forbidden action type."""
    agent = create_test_agent(db, mode=mode, autonomy={"dangerous": 4})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "dangerous", "do something risky")
    result = gate.execute(fn)

    assert fn.calls == 0
    assert result is None
    assert gate.proposed_action.decision == "denied"


def test_unlisted_action_type_defaults_to_forbidden(db: Session) -> None:
    """Least privilege: an action type the agent's spec never declared is
    denied, not allowed — silence means "not allowed", not "anything goes".
    """
    agent = create_test_agent(db, mode="live", autonomy={})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(db, agent, run, "something_unplanned", None)
    gate.execute(fn)

    assert fn.calls == 0
    assert gate.proposed_action.decision == "denied"
    assert gate.proposed_action.autonomy_level == 4


def test_level_3_creates_a_pending_approval(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"ask_first": 3})
    run = _start_run(db, agent)
    fn = _Recorder()

    gate = propose_action(
        db, agent, run, "ask_first", "needs approval", payload={"x": 1}
    )
    result = gate.execute(fn)

    # The real side effect never lives in `fn` for a level-3 action — it
    # only runs later, from the stored `payload`, via a registered
    # executor (app.agents.core.executors), once approved.
    assert fn.calls == 0
    assert result is None
    assert gate.proposed_action.decision == "pending_approval"
    assert gate.proposed_action.payload == {"x": 1}

    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == gate.proposed_action.id)
    ).one()
    assert approval.status == "pending"
    assert approval.resolved_at is None
    assert approval.expires_at > approval.requested_at


def test_unknown_autonomy_level_raises(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"weird": 99})
    run = _start_run(db, agent)

    with pytest.raises(UnknownAutonomyLevelError):
        propose_action(db, agent, run, "weird", None)


def test_proposed_action_is_persisted(db: Session) -> None:
    agent = create_test_agent(db, mode="live", autonomy={"write": 1})
    run = _start_run(db, agent)

    gate = propose_action(db, agent, run, "write", "writing something")

    stored = db.exec(
        select(ProposedAction).where(ProposedAction.id == gate.proposed_action.id)
    ).one()
    assert stored.run_id == run.id
    assert stored.action_type == "write"
    assert stored.payload_summary == "writing something"
