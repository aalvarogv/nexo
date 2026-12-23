"""Resolving level-3 (ask-first) proposed actions.

A pending `Approval` is created by `app.agents.core.rules.propose_action`;
it is resolved here, outside the rules engine, because resolving one is a
human decision — approve, reject or let it expire — not something another
run or the rules engine decides on its own. See
docs/decisions/0008-approvals.md.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlmodel import Session, col, select

from app.agents.core.executors import (
    get_action_executor,
    get_payload_model,
    get_payload_schema,
)
from app.agents.core.notifications import deliver, should_deliver_now
from app.agents.models import (
    Agent,
    AgentRun,
    Approval,
    ApprovalPublic,
    Notification,
    ProposedAction,
)
from app.models import get_datetime_utc

# How long an owner has to decide before a pending approval auto-denies
# (architecture.md §4: "default: deny on expiry"). Not yet per-agent
# configurable — nothing has needed a different window so far.
DEFAULT_APPROVAL_EXPIRY_HOURS = 24


class ApprovalNotPendingError(ValueError):
    pass


class NoActionExecutorError(ValueError):
    pass


class ApprovalExpiredError(ApprovalNotPendingError):
    pass


class PayloadNotEditableError(ValueError):
    pass


class InvalidEditedPayloadError(ValueError):
    def __init__(self, errors: list[dict[str, Any]]) -> None:
        super().__init__("edited payload does not match the action's schema")
        self.errors = errors


def create_approval(
    session: Session,
    agent: Agent,
    run: AgentRun,
    proposed_action: ProposedAction,
    *,
    expires_at: datetime | None = None,
) -> Approval:
    """Opens a pending approval for a level-3 proposed action and announces
    it with an in-app notification that links to it.

    The single place an `Approval` is created, so "every approval is
    announced" holds by construction rather than by each caller remembering
    to notify. The notification follows the agent's notification policy
    (quiet hours / digest) like any other, and is echoed to Telegram when
    delivered immediately.
    """
    now = get_datetime_utc()
    approval = Approval(
        proposed_action_id=proposed_action.id,
        expires_at=expires_at or now + timedelta(hours=DEFAULT_APPROVAL_EXPIRY_HOURS),
        original_payload=proposed_action.payload,
    )
    session.add(approval)

    notification = Notification(
        agent_id=agent.id,
        run_id=run.id,
        approval_id=approval.id,
        title=f"{agent.name} needs your approval",
        body=proposed_action.payload_summary or proposed_action.action_type,
        sent_at=now if should_deliver_now(agent, now) else None,
    )
    session.add(notification)
    session.commit()
    session.refresh(approval)
    deliver(notification)
    return approval


def expire_pending_approvals(session: Session, now: datetime | None = None) -> int:
    """Marks every pending approval past its expiry as expired — "deny on
    expiry" (architecture.md §4). Checked lazily (when the inbox is read,
    and once per `/agents/trigger-due` sweep) rather than by its own
    scheduled job. Returns how many were expired.
    """
    now = now or get_datetime_utc()
    expired = session.exec(
        select(Approval).where(Approval.status == "pending", Approval.expires_at <= now)
    ).all()
    for approval in expired:
        _mark_expired(session, approval, now)
    if expired:
        session.commit()
    return len(expired)


def _mark_expired(session: Session, approval: Approval, now: datetime) -> None:
    approval.status = "expired"
    approval.resolved_at = now
    proposed_action = session.get(ProposedAction, approval.proposed_action_id)
    if proposed_action is not None:
        proposed_action.decision = "expired"
        session.add(proposed_action)
    session.add(approval)


def _validate_edited_payload(
    action_type: str, edited_payload: dict[str, Any]
) -> dict[str, Any]:
    """Checks an owner's edit against the action type's payload model, so
    nothing an executor wasn't written to handle can reach it. Returns the
    normalised payload (coerced types, defaults filled in) — that, not the
    raw edit, is what gets stored and executed.
    """
    model = get_payload_model(action_type)
    if model is None:
        raise PayloadNotEditableError(action_type)
    try:
        validated = model.model_validate(edited_payload)
    except ValidationError as error:
        raise InvalidEditedPayloadError(
            [
                {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                for e in error.errors()
            ]
        ) from error
    return validated.model_dump(mode="json")


def decide_approval(
    session: Session,
    approval: Approval,
    proposed_action: ProposedAction,
    agent: Agent,
    run: AgentRun,
    *,
    decision: str,
    edited_payload: dict[str, Any] | None = None,
) -> Approval:
    """Approves or rejects a pending approval.

    On approval, the registered executor for the action's `action_type`
    runs *before* anything is committed — if it raises, the approval stays
    pending (nothing here is persisted), so a failed execution never looks
    like a successful one in the audit trail.

    Expiry is enforced here, at decision time, not only by the lazy sweep
    (`expire_pending_approvals`): an approval past `expires_at` is marked
    expired and refused even if no sweep has run since it lapsed.
    """
    if decision not in ("approved", "rejected"):
        raise ValueError(f"unknown decision: {decision!r}")
    if approval.status != "pending":
        raise ApprovalNotPendingError(approval.status)
    now = get_datetime_utc()
    if approval.expires_at <= now:
        _mark_expired(session, approval, now)
        session.commit()
        raise ApprovalExpiredError("expired")

    if decision == "approved":
        if edited_payload is not None and edited_payload != proposed_action.payload:
            normalised = _validate_edited_payload(
                proposed_action.action_type, edited_payload
            )
            approval.edited_payload = normalised
            proposed_action.payload = normalised
        executor = get_action_executor(proposed_action.action_type)
        if executor is None:
            raise NoActionExecutorError(proposed_action.action_type)
        executor(session, agent, run, proposed_action)

    approval.status = decision
    approval.resolved_at = now
    proposed_action.decision = decision
    if decision == "approved":
        proposed_action.executed_at = now

    session.add(approval)
    session.add(proposed_action)
    session.commit()
    session.refresh(approval)
    return approval


def build_approval_public(session: Session, approval: Approval) -> ApprovalPublic:
    """Joins in enough of the approval's proposed action/run/agent to
    render an inbox row without a second round trip from the frontend.
    """
    proposed_action = session.get(ProposedAction, approval.proposed_action_id)
    assert proposed_action is not None  # FK, cascade-deleted together
    run = session.get(AgentRun, proposed_action.run_id)
    assert run is not None
    agent = session.get(Agent, run.agent_id)
    assert agent is not None
    return ApprovalPublic(
        id=approval.id,
        proposed_action_id=approval.proposed_action_id,
        status=approval.status,
        requested_at=approval.requested_at,
        resolved_at=approval.resolved_at,
        expires_at=approval.expires_at,
        agent_id=agent.id,
        agent_name=agent.name,
        action_type=proposed_action.action_type,
        payload_summary=proposed_action.payload_summary,
        payload=proposed_action.payload,
        original_payload=approval.original_payload,
        edited_payload=approval.edited_payload,
        payload_schema=get_payload_schema(proposed_action.action_type),
    )


def list_approvals(
    session: Session, status: str | None, agent_id: uuid.UUID | None = None
) -> list[ApprovalPublic]:
    statement = select(Approval).order_by(col(Approval.requested_at).desc())
    if status is not None:
        statement = statement.where(Approval.status == status)
    if agent_id is not None:
        statement = (
            statement.join(ProposedAction)
            .join(AgentRun, col(AgentRun.id) == col(ProposedAction.run_id))
            .where(AgentRun.agent_id == agent_id)
        )
    approvals = session.exec(statement).all()
    return [build_approval_public(session, approval) for approval in approvals]
