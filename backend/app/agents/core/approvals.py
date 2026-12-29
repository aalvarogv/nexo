"""Resolving level-3 (ask-first) proposed actions.

A pending `Approval` is created by `app.agents.core.rules.propose_action`;
it is resolved here, outside the rules engine, because resolving one is a
human decision — approve, reject or let it expire — not something another
run or the rules engine decides on its own. See
docs/decisions/0008-approvals.md.
"""

import math
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import event
from sqlmodel import Session, col, select, update

from app.agents.core.errors import log_action_failure, public_error_message
from app.agents.core.executors import (
    get_action_executor,
    get_payload_model,
    get_payload_schema,
    get_resolution_hook,
    read_only_fields,
)
from app.agents.core.notifications import (
    deliver,
    notification_sensitivity,
    should_deliver_now,
)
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


class ApprovalExecutionFailedError(ValueError):
    """The owner approved, but the executor raised. By the time this
    propagates the approval is already committed as "failed", with the
    reason in `proposed_action.error` — never as "approved".
    """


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
        # Generic by construction: external channels may show the title of
        # a private notification, never its body.
        title=f"{agent.name} needs your approval",
        body=proposed_action.payload_summary or proposed_action.action_type,
        sensitivity=notification_sensitivity(agent, proposed_action.action_type),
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
    lapsed = session.exec(
        select(Approval.id).where(
            Approval.status == "pending", Approval.expires_at <= now
        )
    ).all()
    count = sum(_mark_expired(session, approval_id, now) for approval_id in lapsed)
    session.commit()
    return count


def _run_resolution_hook(session: Session, approval_id: uuid.UUID) -> None:
    """Calls the action type's resolution hook, if any, on fresh rows (the
    status may just have been set by a Core `UPDATE`). Never commits."""
    approval = session.get(Approval, approval_id)
    if approval is None:
        return
    session.refresh(approval)
    proposed_action = session.get(ProposedAction, approval.proposed_action_id)
    if proposed_action is None:
        return
    session.refresh(proposed_action)
    hook = get_resolution_hook(proposed_action.action_type)
    if hook is not None:
        hook(session, proposed_action, approval)
        session.add(approval)
        session.add(proposed_action)


def _mark_expired(session: Session, approval_id: uuid.UUID, now: datetime) -> bool:
    """Conditional, like the decision claim: only a still-pending, lapsed
    approval is expired, so a decision committed in between is never
    overwritten. Returns whether it expired it.
    """
    expired = session.exec(
        update(Approval)
        .where(
            col(Approval.id) == approval_id,
            col(Approval.status) == "pending",
            col(Approval.expires_at) <= now,
        )
        .values(status="expired", resolved_at=now)
        .returning(col(Approval.proposed_action_id))
    ).first()
    if expired is None:
        return False
    session.exec(
        update(ProposedAction)
        .where(col(ProposedAction.id) == expired[0])
        .values(decision="expired")
    )
    _run_resolution_hook(session, approval_id)
    return True


class ExecutorCommitError(RuntimeError):
    """An action executor tried to commit. Executors run inside the
    decision's transaction; a commit there would make their effect (and
    the claim) durable before the decision is final.
    """


@contextmanager
def _executor_transaction(session: Session) -> Iterator[None]:
    """Runs an executor in a SAVEPOINT, with commits refused while it runs.

    The savepoint lets a failed executor's effect be undone on its own,
    without releasing the claim's row lock, so the failure is recorded in
    the same transaction and no other decision can slip in between.

    Commits are refused on both paths an executor could take: the
    Session's (`before_commit`) and the raw connection's (`commit`, for
    `session.connection().commit()`). And after the executor returns, the
    savepoint must still be the active transaction — if anything ended it
    some other way (a rollback, a commit through another route), that's
    an `ExecutorCommitError` too. A guard rail for in-repo code, not a
    sandbox: a separate engine or session opened inside an executor is
    out of its reach (and is ruled out by review).
    """

    connection_commit_refused = False

    def refuse(*_args: object) -> None:
        raise ExecutorCommitError("an action executor must not commit")

    def refuse_connection_commit(*_args: object) -> None:
        nonlocal connection_commit_refused
        connection_commit_refused = True
        refuse()

    nested = session.begin_nested()
    connection = session.connection()
    event.listen(session, "before_commit", refuse)
    event.listen(connection, "commit", refuse_connection_commit)

    def unlisten() -> None:
        event.remove(session, "before_commit", refuse)
        event.remove(connection, "commit", refuse_connection_commit)

    try:
        yield
    except BaseException:
        unlisten()
        if connection_commit_refused:
            # A refused connection-level commit leaves the transaction
            # unusable (the savepoint is already detached from it): roll
            # back all of it, claim included. Nothing was committed; the
            # approval is back to pending, and recording the failure will
            # find the claim gone and refuse the decision.
            session.rollback()
        else:
            try:
                nested.rollback()
            except Exception:
                session.rollback()
        raise
    unlisten()
    if not (nested.is_active and session.in_nested_transaction()):
        raise ExecutorCommitError(
            "the executor ended its transaction (commit or rollback)"
        )
    nested.commit()


def _normalised(
    model: type[BaseModel], payload: dict[str, Any] | None
) -> dict[str, Any]:
    try:
        return model.model_validate(payload or {}).model_dump(mode="json")
    except ValidationError:
        return dict(payload or {})


def _validate_edited_payload(
    action_type: str,
    edited_payload: dict[str, Any],
    original_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Checks an owner's edit against the action type's payload model, so
    nothing an executor wasn't written to handle can reach it, and refuses
    any change to a read-only field (e.g. the agent the action targets).
    Returns the normalised payload (coerced types, defaults filled in) —
    that, not the raw edit, is what gets stored and executed.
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
    normalised = validated.model_dump(mode="json")

    original = _normalised(model, original_payload)
    changed = [
        name
        for name in sorted(read_only_fields(model))
        if normalised.get(name) != original.get(name)
    ]
    if changed:
        raise InvalidEditedPayloadError(
            [
                {
                    "loc": [name],
                    "msg": "This field can't be changed",
                    "type": "read_only",
                }
                for name in changed
            ]
        )
    return normalised


def _record_failure(
    session: Session,
    approval_id: uuid.UUID,
    proposed_action_id: uuid.UUID,
    error: Exception,
    edited_payload: dict[str, Any] | None,
    now: datetime,
    claimed_status: str,
) -> None:
    """Runs after the executor's savepoint was rolled back, still inside
    the transaction that claimed the approval (its row lock held), so no
    other decision can land between the failure and its record. Only a
    sanitised message is stored; the full error goes to the server logs.

    Conditional on still holding this request's claim (`claimed_status`
    set at `now`): if the executor managed to end the transaction anyway,
    the claim is gone and someone else may have decided since — then
    nothing is overwritten and the decision is refused instead.
    """
    recorded = session.exec(
        update(Approval)
        .where(
            col(Approval.id) == approval_id,
            col(Approval.status) == claimed_status,
            col(Approval.resolved_at) == now,
        )
        .values(status="failed", resolved_at=now, edited_payload=edited_payload)
        .returning(col(Approval.id))
    ).first()
    if recorded is None:
        session.rollback()
        raise ApprovalNotPendingError(
            "the decision's claim was lost while the action ran; reload and retry"
        )
    values: dict[str, Any] = {
        "decision": "failed",
        "error": public_error_message(error),
    }
    if edited_payload is not None:
        values["payload"] = edited_payload
    session.exec(
        update(ProposedAction)
        .where(col(ProposedAction.id) == proposed_action_id)
        .values(**values)
    )
    _run_resolution_hook(session, approval_id)
    session.commit()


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
    """Approves or rejects a pending approval, in one transaction:

    1. Claim it: `UPDATE approval ... WHERE status='pending' AND
       expires_at > now RETURNING id`. The row stays locked until commit,
       so a concurrent decision on the same approval waits, then finds it
       no longer pending and is refused — exactly one decision wins, and
       an executor never runs twice. A lapsed `expires_at` fails the claim
       too, so expiry is enforced at execution time, not just by the
       lazy sweep.
    2. On approval, run the executor in a savepoint, with commits refused.
    3. Commit the effect and the final status together.

    If the executor raises, its savepoint is rolled back and the approval
    is recorded as "failed" in the same transaction, then
    `ApprovalExecutionFailedError` propagates with a sanitised message —
    it never ends as "approved". If even recording the failure fails,
    everything is rolled back and the approval stays pending.
    """
    if decision not in ("approved", "rejected"):
        raise ValueError(f"unknown decision: {decision!r}")

    approval_id = approval.id
    proposed_action_id = proposed_action.id
    # Read now: after a failed executor the ORM object may be expired, and
    # the failure path must not need the database to log it.
    action_type = proposed_action.action_type
    normalised: dict[str, Any] | None = None
    executor = None
    if decision == "approved":
        executor = get_action_executor(proposed_action.action_type)
        if executor is None:
            raise NoActionExecutorError(proposed_action.action_type)
        if edited_payload is not None and edited_payload != proposed_action.payload:
            normalised = _validate_edited_payload(
                proposed_action.action_type,
                edited_payload,
                approval.original_payload
                if approval.original_payload is not None
                else proposed_action.payload,
            )

    now = get_datetime_utc()
    claimed = session.exec(
        update(Approval)
        .where(
            col(Approval.id) == approval_id,
            col(Approval.status) == "pending",
            col(Approval.expires_at) > now,
        )
        .values(status=decision, resolved_at=now)
        .returning(col(Approval.id))
    ).first()
    if claimed is None:
        session.rollback()
        session.refresh(approval)
        if approval.status == "pending" and _mark_expired(session, approval.id, now):
            session.commit()
            raise ApprovalExpiredError("expired")
        session.refresh(approval)
        raise ApprovalNotPendingError(approval.status)

    if executor is not None:
        if normalised is not None:
            approval.edited_payload = normalised
            proposed_action.payload = normalised
        try:
            with _executor_transaction(session):
                executor(session, agent, run, proposed_action)
        except Exception as error:
            log_action_failure(action_type, error)
            try:
                _record_failure(
                    session,
                    approval_id,
                    proposed_action_id,
                    error,
                    normalised,
                    now,
                    claimed_status=decision,
                )
            except Exception:
                session.rollback()
                raise
            raise ApprovalExecutionFailedError(public_error_message(error)) from error
        proposed_action.executed_at = now

    proposed_action.decision = decision
    session.add(approval)
    session.add(proposed_action)
    session.flush()
    _run_resolution_hook(session, approval_id)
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
    return _approval_public(approval, proposed_action, agent)


def _approval_public(
    approval: Approval, proposed_action: ProposedAction, agent: Agent
) -> ApprovalPublic:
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
        seconds_remaining=_seconds_remaining(approval),
        error=proposed_action.error if approval.status == "failed" else None,
    )


def _seconds_remaining(approval: Approval) -> int | None:
    if approval.status != "pending":
        return None
    remaining = (approval.expires_at - get_datetime_utc()).total_seconds()
    # Rounded up: a still-pending approval reports at least 1s, so a client
    # counting down to 0 only refetches once it has really lapsed.
    return max(0, math.ceil(remaining))


def list_approvals(
    session: Session,
    status: str | None,
    agent_id: uuid.UUID | None = None,
    *,
    resolved_since: datetime | None = None,
) -> list[ApprovalPublic]:
    # One joined query, not three lookups per row: the inbox polls this.
    statement = (
        select(Approval, ProposedAction, Agent)
        .join(
            ProposedAction, col(ProposedAction.id) == col(Approval.proposed_action_id)
        )
        .join(AgentRun, col(AgentRun.id) == col(ProposedAction.run_id))
        .join(Agent, col(Agent.id) == col(AgentRun.agent_id))
        .order_by(col(Approval.requested_at).desc())
    )
    if status is not None:
        statement = statement.where(Approval.status == status)
    if agent_id is not None:
        statement = statement.where(AgentRun.agent_id == agent_id)
    if resolved_since is not None:
        # Implies "resolved" (a pending approval has no resolved_at) —
        # the Agents "Your decisions log" card's own 90-day window.
        statement = statement.where(col(Approval.resolved_at) >= resolved_since)
    return [
        _approval_public(approval, proposed_action, agent)
        for approval, proposed_action, agent in session.exec(statement).all()
    ]
