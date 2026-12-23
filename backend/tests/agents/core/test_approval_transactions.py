"""decide_approval's transactional guarantees: one decision wins, an
executor that fails leaves no effect behind and ends the approval as
"failed", and read-only payload fields can't be edited.
"""

import threading
import uuid
from datetime import timedelta
from typing import Any

import pytest
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.agents.core.approvals import (
    ApprovalExecutionFailedError,
    ApprovalNotPendingError,
    ExecutorCommitError,
    InvalidEditedPayloadError,
    build_approval_public,
    decide_approval,
)
from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import (
    InvalidPayloadModelError,
    register_action_executor,
)
from app.agents.core.rules import propose_action
from app.agents.models import Agent, AgentRun, Approval, ProposedAction
from app.core.db import engine
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


def _propose(
    db: Session, action_type: str, payload: dict[str, Any] | None = None
) -> tuple[Agent, AgentRun, ProposedAction, Approval]:
    agent = create_test_agent(db, mode="live", autonomy={action_type: 3})
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    gate = propose_action(db, agent, run, action_type, "decide me", payload=payload)
    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == gate.proposed_action.id)
    ).one()
    return agent, run, gate.proposed_action, approval


def _decide_in_own_session(
    approval_id: uuid.UUID, decision: str = "approved"
) -> Approval:
    with Session(engine) as session:
        approval = session.get(Approval, approval_id)
        assert approval is not None
        proposed_action = session.get(ProposedAction, approval.proposed_action_id)
        assert proposed_action is not None
        run = session.get(AgentRun, proposed_action.run_id)
        assert run is not None
        agent = session.get(Agent, run.agent_id)
        assert agent is not None
        return decide_approval(
            session, approval, proposed_action, agent, run, decision=decision
        )


def test_two_concurrent_approvals_execute_the_action_exactly_once(
    db: Session,
) -> None:
    calls: list[uuid.UUID] = []
    entered = threading.Event()
    release = threading.Event()

    @register_action_executor("test_tx_concurrent")
    def _execute(
        _session: Session, _agent: Agent, _run: AgentRun, action: ProposedAction
    ) -> None:
        calls.append(action.id)
        entered.set()
        release.wait(timeout=5)

    _agent, _run, _action, approval = _propose(db, "test_tx_concurrent")
    outcomes: dict[str, object] = {}

    def first() -> None:
        outcomes["first"] = _decide_in_own_session(approval.id).status

    def second() -> None:
        entered.wait(timeout=5)
        try:
            _decide_in_own_session(approval.id)
            outcomes["second"] = "approved"
        except ApprovalNotPendingError as error:
            outcomes["second"] = error

    threads = [threading.Thread(target=first), threading.Thread(target=second)]
    for thread in threads:
        thread.start()
    entered.wait(timeout=5)
    # Give the second decision time to reach (and block on) the row lock.
    threading.Event().wait(0.3)
    release.set()
    for thread in threads:
        thread.join(timeout=10)

    assert outcomes["first"] == "approved"
    assert isinstance(outcomes["second"], ApprovalNotPendingError)
    assert len(calls) == 1


class _Marker(BaseModel):
    agent_id: uuid.UUID


def test_a_failing_executor_rolls_back_its_effect_and_ends_as_failed(
    db: Session,
) -> None:
    target = create_test_agent(db)
    original_name = target.name

    @register_action_executor("test_tx_failing", payload_model=_Marker)
    def _execute(
        session: Session, _agent: Agent, _run: AgentRun, action: ProposedAction
    ) -> None:
        victim = session.get(Agent, uuid.UUID((action.payload or {})["agent_id"]))
        assert victim is not None
        victim.name = "half-applied"
        session.add(victim)
        session.flush()
        raise RuntimeError("downstream service unavailable")

    agent, run, action, approval = _propose(
        db, "test_tx_failing", {"agent_id": str(target.id)}
    )

    with pytest.raises(ApprovalExecutionFailedError):
        decide_approval(db, approval, action, agent, run, decision="approved")

    db.refresh(target)
    db.refresh(approval)
    db.refresh(action)
    assert target.name == original_name
    assert approval.status == "failed"
    assert approval.resolved_at is not None
    assert action.decision == "failed"
    assert action.error == "RuntimeError — see server logs"
    assert action.executed_at is None
    assert build_approval_public(db, approval).error == action.error


def test_an_executor_that_commits_is_refused_and_its_effect_rolled_back(
    db: Session,
) -> None:
    target = create_test_agent(db)
    original_name = target.name

    @register_action_executor("test_tx_commits", payload_model=_Marker)
    def _execute(
        session: Session, _agent: Agent, _run: AgentRun, action: ProposedAction
    ) -> None:
        victim = session.get(Agent, uuid.UUID((action.payload or {})["agent_id"]))
        assert victim is not None
        victim.name = "committed too early"
        session.add(victim)
        session.commit()

    agent, run, action, approval = _propose(
        db, "test_tx_commits", {"agent_id": str(target.id)}
    )

    with pytest.raises(ApprovalExecutionFailedError) as raised:
        decide_approval(db, approval, action, agent, run, decision="approved")

    assert isinstance(raised.value.__cause__, ExecutorCommitError)
    db.refresh(target)
    db.refresh(approval)
    db.refresh(action)
    assert target.name == original_name
    assert approval.status == "failed"
    assert action.decision == "failed"
    assert action.error == "ExecutorCommitError — see server logs"
    # Commits work again once the executor is done.
    db.commit()


def test_a_precondition_failure_keeps_its_message(db: Session) -> None:
    @register_action_executor("test_tx_precondition")
    def _execute(*_args: object) -> None:
        raise ActionPreconditionError("the target was resumed by hand")

    agent, run, action, approval = _propose(db, "test_tx_precondition", {})

    with pytest.raises(ApprovalExecutionFailedError, match="resumed by hand"):
        decide_approval(db, approval, action, agent, run, decision="approved")

    db.refresh(action)
    assert action.error == "the target was resumed by hand"


def test_a_read_only_field_with_an_alias_is_refused_at_registration() -> None:
    class Aliased(BaseModel):
        target: str = Field(alias="targetId", json_schema_extra={"readOnly": True})

    with pytest.raises(InvalidPayloadModelError):
        register_action_executor("test_tx_aliased", payload_model=Aliased)(
            lambda *_args: None
        )


class _Targeted(BaseModel):
    target_id: uuid.UUID = Field(json_schema_extra={"readOnly": True})
    note: str


def test_an_edit_that_changes_a_read_only_field_is_refused(db: Session) -> None:
    calls: list[object] = []

    @register_action_executor("test_tx_read_only", payload_model=_Targeted)
    def _execute(*_args: object) -> None:
        calls.append(_args)

    target_id = str(uuid.uuid4())
    agent, run, action, approval = _propose(
        db, "test_tx_read_only", {"target_id": target_id, "note": "a"}
    )

    with pytest.raises(InvalidEditedPayloadError) as exc_info:
        decide_approval(
            db,
            approval,
            action,
            agent,
            run,
            decision="approved",
            edited_payload={"target_id": str(uuid.uuid4()), "note": "b"},
        )
    assert exc_info.value.errors == [
        {
            "loc": ["target_id"],
            "msg": "This field can't be changed",
            "type": "read_only",
        }
    ]
    assert calls == []
    db.refresh(approval)
    assert approval.status == "pending"

    # Editing only the free field is fine; the read-only one is kept.
    decide_approval(
        db,
        approval,
        action,
        agent,
        run,
        decision="approved",
        edited_payload={"target_id": target_id, "note": "b"},
    )
    assert approval.edited_payload == {"target_id": target_id, "note": "b"}


def test_seconds_remaining_is_server_computed_for_pending_only(db: Session) -> None:
    @register_action_executor("test_tx_seconds")
    def _execute(*_args: object) -> None:
        pass

    agent, run, action, approval = _propose(db, "test_tx_seconds")
    approval.expires_at = get_datetime_utc() + timedelta(seconds=90)
    db.add(approval)
    db.commit()

    remaining = build_approval_public(db, approval).seconds_remaining
    assert remaining is not None and 88 <= remaining <= 90

    decide_approval(db, approval, action, agent, run, decision="rejected")
    assert build_approval_public(db, approval).seconds_remaining is None


# The refused commit detaches the savepoint; SQLAlchemy warns about that
# on the full rollback that follows — expected in this scenario.
@pytest.mark.filterwarnings("ignore:nested transaction already deassociated")
def test_an_executor_committing_through_the_raw_connection_is_refused(
    db: Session,
) -> None:
    target = create_test_agent(db)
    original_name = target.name

    @register_action_executor("test_tx_connection_commit", payload_model=_Marker)
    def _execute(
        session: Session, _agent: Agent, _run: AgentRun, action: ProposedAction
    ) -> None:
        victim = session.get(Agent, uuid.UUID((action.payload or {})["agent_id"]))
        assert victim is not None
        victim.name = "committed behind the session's back"
        session.add(victim)
        session.flush()
        session.connection().commit()

    agent, run, action, approval = _propose(
        db, "test_tx_connection_commit", {"agent_id": str(target.id)}
    )

    # The refused commit invalidates the transaction, so the claim goes
    # with it: the decision is refused rather than recorded.
    with pytest.raises(ApprovalNotPendingError, match="claim was lost"):
        decide_approval(db, approval, action, agent, run, decision="approved")

    # Checked from a fresh session: nothing of the effect reached the
    # database, and the approval can still be decided.
    with Session(engine) as fresh:
        stored_target = fresh.get(Agent, target.id)
        stored_approval = fresh.get(Approval, approval.id)
        assert stored_target is not None and stored_approval is not None
        assert stored_target.name == original_name
        assert stored_approval.status == "pending"


def test_an_executor_that_rolls_back_loses_the_claim_and_overwrites_nothing(
    db: Session,
) -> None:
    @register_action_executor("test_tx_rolls_back")
    def _execute(session: Session, *_args: object) -> None:
        session.rollback()

    agent, run, action, approval = _propose(db, "test_tx_rolls_back", {})

    with pytest.raises(ApprovalNotPendingError, match="claim was lost"):
        decide_approval(db, approval, action, agent, run, decision="approved")

    with Session(engine) as fresh:
        stored = fresh.get(Approval, approval.id)
        assert stored is not None
        # The claim was rolled back with everything else: still pending,
        # so it can be decided again — never a "failed" written over a
        # state this request no longer owned.
        assert stored.status == "pending"
