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

from sqlmodel import Session, col, select

from app.agents.core.executors import get_action_executor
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
        approval.status = "expired"
        approval.resolved_at = now
        proposed_action = session.get(ProposedAction, approval.proposed_action_id)
        if proposed_action is not None:
            proposed_action.decision = "expired"
            session.add(proposed_action)
        session.add(approval)
    if expired:
        session.commit()
    return len(expired)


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
    """
    if decision not in ("approved", "rejected"):
        raise ValueError(f"unknown decision: {decision!r}")
    if approval.status != "pending":
        raise ApprovalNotPendingError(approval.status)

    if decision == "approved":
        if edited_payload is not None:
            proposed_action.payload = edited_payload
        executor = get_action_executor(proposed_action.action_type)
        if executor is None:
            raise NoActionExecutorError(proposed_action.action_type)
        executor(session, agent, run, proposed_action)

    now = get_datetime_utc()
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
