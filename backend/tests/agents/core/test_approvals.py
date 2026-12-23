from datetime import timedelta

import pytest
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.agents.core.approvals import (
    ApprovalExpiredError,
    ApprovalNotPendingError,
    InvalidEditedPayloadError,
    NoActionExecutorError,
    PayloadNotEditableError,
    build_approval_public,
    decide_approval,
    expire_pending_approvals,
    list_approvals,
)
from app.agents.core.executors import register_action_executor
from app.agents.core.rules import propose_action
from app.agents.models import Agent, AgentRun, Approval, ProposedAction
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _CountPayload(BaseModel):
    a: int = Field(ge=0, le=10)


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _propose_level_3(
    db: Session, *, payload: dict | None = None
) -> tuple[Agent, AgentRun, ProposedAction, Approval]:
    agent = create_test_agent(db, mode="live", autonomy={"test_approve_me": 3})
    run = _start_run(db, agent)
    gate = propose_action(
        db, agent, run, "test_approve_me", "needs approval", payload=payload
    )
    approval = select_approval_for(db, gate.proposed_action.id)
    return agent, run, gate.proposed_action, approval


def select_approval_for(db: Session, proposed_action_id) -> Approval:  # type: ignore[no-untyped-def]
    from sqlmodel import select

    return db.exec(
        select(Approval).where(Approval.proposed_action_id == proposed_action_id)
    ).one()


def test_expire_pending_approvals_only_expires_overdue_ones(db: Session) -> None:
    _agent, _run, proposed_action, approval = _propose_level_3(db)
    now = get_datetime_utc()

    # Not due yet.
    assert expire_pending_approvals(db, now) == 0
    db.refresh(approval)
    assert approval.status == "pending"

    # Push it into the past and expire again.
    approval.expires_at = now - timedelta(minutes=1)
    db.add(approval)
    db.commit()

    assert expire_pending_approvals(db, now) == 1
    db.refresh(approval)
    db.refresh(proposed_action)
    assert approval.status == "expired"
    assert approval.resolved_at == now
    assert proposed_action.decision == "expired"


def test_decide_approval_rejects(db: Session) -> None:
    agent, run, proposed_action, approval = _propose_level_3(db)

    result = decide_approval(
        db, approval, proposed_action, agent, run, decision="rejected"
    )

    assert result.status == "rejected"
    assert result.resolved_at is not None
    db.refresh(proposed_action)
    assert proposed_action.decision == "rejected"
    assert proposed_action.executed_at is None


def test_decide_approval_approves_and_runs_the_registered_executor(
    db: Session,
) -> None:
    calls: list[dict] = []

    @register_action_executor("test_approve_and_execute")
    def _execute(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        proposed_action: ProposedAction,
    ) -> None:
        calls.append(proposed_action.payload)

    agent = create_test_agent(db, mode="live", autonomy={"test_approve_and_execute": 3})
    run = _start_run(db, agent)
    gate = propose_action(
        db,
        agent,
        run,
        "test_approve_and_execute",
        "needs approval",
        payload={"target": "x"},
    )
    approval = select_approval_for(db, gate.proposed_action.id)

    result = decide_approval(
        db, approval, gate.proposed_action, agent, run, decision="approved"
    )

    assert result.status == "approved"
    assert calls == [{"target": "x"}]
    db.refresh(gate.proposed_action)
    assert gate.proposed_action.decision == "approved"
    assert gate.proposed_action.executed_at is not None


def test_decide_approval_with_edited_payload_passes_the_edit_to_the_executor(
    db: Session,
) -> None:
    calls: list[dict] = []

    @register_action_executor("test_approve_edited", payload_model=_CountPayload)
    def _execute(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        proposed_action: ProposedAction,
    ) -> None:
        calls.append(proposed_action.payload)

    agent = create_test_agent(db, mode="live", autonomy={"test_approve_edited": 3})
    run = _start_run(db, agent)
    gate = propose_action(
        db, agent, run, "test_approve_edited", "needs approval", payload={"a": 1}
    )
    approval = select_approval_for(db, gate.proposed_action.id)

    decide_approval(
        db,
        approval,
        gate.proposed_action,
        agent,
        run,
        decision="approved",
        edited_payload={"a": 2},
    )

    assert calls == [{"a": 2}]
    db.refresh(gate.proposed_action)
    assert gate.proposed_action.payload == {"a": 2}


def test_decide_approval_without_a_registered_executor_raises_and_stays_pending(
    db: Session,
) -> None:
    agent, run, proposed_action, approval = _propose_level_3(db)

    with pytest.raises(NoActionExecutorError):
        decide_approval(db, approval, proposed_action, agent, run, decision="approved")

    db.refresh(approval)
    assert approval.status == "pending"


def test_decide_approval_on_an_already_resolved_approval_raises(
    db: Session,
) -> None:
    agent, run, proposed_action, approval = _propose_level_3(db)
    decide_approval(db, approval, proposed_action, agent, run, decision="rejected")

    with pytest.raises(ApprovalNotPendingError):
        decide_approval(db, approval, proposed_action, agent, run, decision="rejected")


def test_list_approvals_filters_by_status_and_build_approval_public_joins_the_agent(
    db: Session,
) -> None:
    agent, _run, proposed_action, approval = _propose_level_3(db, payload={"k": "v"})

    pending = list_approvals(db, "pending")
    assert approval.id in [a.id for a in pending]

    public = build_approval_public(db, approval)
    assert public.agent_id == agent.id
    assert public.agent_name == agent.name
    assert public.action_type == "test_approve_me"
    assert public.payload == {"k": "v"}

    assert approval.id not in [a.id for a in list_approvals(db, "approved")]


def test_proposing_a_level_3_action_creates_a_notification_linking_to_it(
    db: Session,
) -> None:
    from sqlmodel import select

    from app.agents.models import Notification

    agent, _run, _proposed_action, approval = _propose_level_3(db)

    notification = db.exec(
        select(Notification).where(Notification.approval_id == approval.id)
    ).one()
    assert notification.agent_id == agent.id
    assert notification.title == f"{agent.name} needs your approval"
    assert notification.body == "needs approval"
    assert notification.read_at is None


def test_list_approvals_filters_by_agent(db: Session) -> None:
    agent_a, _run_a, _pa_a, approval_a = _propose_level_3(db)
    _agent_b, _run_b, _pa_b, approval_b = _propose_level_3(db)

    ids = {row.id for row in list_approvals(db, None, agent_a.id)}

    assert approval_a.id in ids
    assert approval_b.id not in ids


def _propose_editable(
    db: Session, action_type: str, calls: list[dict[str, object] | None]
) -> tuple[Agent, AgentRun, ProposedAction, Approval]:
    @register_action_executor(action_type, payload_model=_CountPayload)
    def _execute(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        proposed_action: ProposedAction,
    ) -> None:
        calls.append(proposed_action.payload)

    agent = create_test_agent(db, mode="live", autonomy={action_type: 3})
    run = _start_run(db, agent)
    gate = propose_action(db, agent, run, action_type, "edit me", payload={"a": 1})
    return (
        agent,
        run,
        gate.proposed_action,
        select_approval_for(db, gate.proposed_action.id),
    )


def test_an_edited_payload_is_normalised_and_both_versions_are_kept(
    db: Session,
) -> None:
    calls: list[dict[str, object] | None] = []
    agent, run, proposed_action, approval = _propose_editable(
        db, "test_edit_audit", calls
    )

    decide_approval(
        db,
        approval,
        proposed_action,
        agent,
        run,
        decision="approved",
        edited_payload={"a": "7"},
    )

    assert calls == [{"a": 7}]  # coerced by the payload model
    db.refresh(approval)
    db.refresh(proposed_action)
    assert approval.original_payload == {"a": 1}
    assert approval.edited_payload == {"a": 7}
    assert proposed_action.payload == {"a": 7}


def test_an_invalid_edit_is_refused_and_nothing_executes(db: Session) -> None:
    calls: list[dict[str, object] | None] = []
    agent, run, proposed_action, approval = _propose_editable(
        db, "test_edit_invalid", calls
    )

    with pytest.raises(InvalidEditedPayloadError) as exc_info:
        decide_approval(
            db,
            approval,
            proposed_action,
            agent,
            run,
            decision="approved",
            edited_payload={"a": 99},
        )

    assert calls == []
    assert exc_info.value.errors[0]["loc"] == ["a"]
    db.refresh(approval)
    assert approval.status == "pending"
    assert approval.edited_payload is None


def test_editing_an_action_type_without_a_payload_model_is_refused(
    db: Session,
) -> None:
    @register_action_executor("test_edit_no_model")
    def _execute(*_args: object) -> None:
        pass

    agent = create_test_agent(db, mode="live", autonomy={"test_edit_no_model": 3})
    run = _start_run(db, agent)
    gate = propose_action(db, agent, run, "test_edit_no_model", payload={"a": 1})
    approval = select_approval_for(db, gate.proposed_action.id)

    with pytest.raises(PayloadNotEditableError):
        decide_approval(
            db,
            approval,
            gate.proposed_action,
            agent,
            run,
            decision="approved",
            edited_payload={"a": 2},
        )

    # An "edit" identical to the original isn't an edit — no model needed.
    decide_approval(
        db,
        approval,
        gate.proposed_action,
        agent,
        run,
        decision="approved",
        edited_payload={"a": 1},
    )
    assert approval.status == "approved"
    assert approval.edited_payload is None


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_deciding_an_approval_past_its_expiry_marks_it_expired_and_refuses(
    db: Session, decision: str
) -> None:
    calls: list[dict[str, object] | None] = []
    agent, run, proposed_action, approval = _propose_editable(
        db, f"test_decide_expired_{decision}", calls
    )
    approval.expires_at = get_datetime_utc() - timedelta(minutes=1)
    db.add(approval)
    db.commit()

    with pytest.raises(ApprovalExpiredError):
        decide_approval(db, approval, proposed_action, agent, run, decision=decision)

    assert calls == []
    db.refresh(approval)
    db.refresh(proposed_action)
    assert approval.status == "expired"
    assert proposed_action.decision == "expired"


def test_build_approval_public_exposes_the_payload_schema(db: Session) -> None:
    agent, run, proposed_action, approval = _propose_editable(
        db, "test_public_schema", []
    )

    public = build_approval_public(db, approval)

    assert public.payload_schema is not None
    assert public.payload_schema["properties"]["a"]["maximum"] == 10
    assert public.original_payload == {"a": 1}
    assert public.edited_payload is None
