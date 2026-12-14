"""The rules engine: decides what happens to a proposed action.

See docs/agents/architecture.md §4. An agent handler never performs a
side-effecting action directly — it calls `propose_action`, gets back a
`ProposedActionGate`, and only that gate decides whether the callback it is
given actually runs. This is what makes "model output never executes
anything directly" true in code, not just in the docs: whatever decided an
action should happen (deterministic code today, a model call later), the
same gate stands between that decision and any real effect.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, TypeVar

from sqlmodel import Session

from app.agents.core.notifications import deliver, should_deliver_now
from app.agents.models import Agent, AgentRun, Approval, Notification, ProposedAction
from app.models import get_datetime_utc

FORBIDDEN_LEVEL = 4
APPROVAL_LEVEL = 3
# How long an owner has to decide before a pending approval auto-denies
# (architecture.md §4: "default: deny on expiry"). Not yet per-agent
# configurable — nothing has needed a different window so far.
DEFAULT_APPROVAL_EXPIRY_HOURS = 24

T = TypeVar("T")


class UnknownAutonomyLevelError(ValueError):
    pass


class ProposedActionGate:
    """Gates a single proposed action's side effect.

    `execute` only calls `fn` when the rules engine decided the action
    should actually run (level 0 always; level 1/2 only in live mode).
    Everything else — dry-run, denied, forbidden, pending approval — returns
    `None` without ever calling `fn`.
    """

    def __init__(
        self,
        session: Session,
        agent: Agent,
        run: AgentRun,
        proposed_action: ProposedAction,
        *,
        should_execute: bool,
        notify_on_success: bool,
    ) -> None:
        self._session = session
        self._agent = agent
        self._run = run
        self.proposed_action = proposed_action
        self._should_execute = should_execute
        self._notify_on_success = notify_on_success

    def execute(self, fn: Callable[[], T]) -> T | None:
        if not self._should_execute:
            return None

        try:
            result = fn()
        except Exception as exc:
            # `propose_action` already committed an optimistic "executed",
            # since deciding to run and actually succeeding are the same
            # instant for almost every caller. When they are not, the
            # audit trail must say so — "executed" must never outlive a
            # callback that actually raised. The exception still
            # propagates: whether that fails the enclosing run step is the
            # caller's call (see e.g. Centinela's deliberate catch around
            # a retrigger that targets an unregistered agent).
            self.proposed_action.decision = "failed"
            self.proposed_action.error = str(exc)[:255]
            self._session.add(self.proposed_action)
            self._session.commit()
            raise

        now = get_datetime_utc()
        self.proposed_action.executed_at = now
        self._session.add(self.proposed_action)

        if self._notify_on_success:
            notification = self._build_notification(now)
            self._session.add(notification)
            deliver(notification)

        self._session.commit()
        return result

    def _build_notification(self, now: datetime) -> Notification:
        title = f"{self._agent.name}: {self.proposed_action.action_type}"
        body = self.proposed_action.payload_summary or title
        return Notification(
            agent_id=self._agent.id,
            run_id=self._run.id,
            title=title,
            body=body,
            sent_at=now if should_deliver_now(self._agent, now) else None,
        )


def propose_action(
    session: Session,
    agent: Agent,
    run: AgentRun,
    action_type: str,
    payload_summary: str | None = None,
    payload: dict[str, Any] | None = None,
) -> ProposedActionGate:
    """Records a proposed action and decides what happens to it.

    The level comes from `agent.autonomy[action_type]`; an action type the
    agent's spec never declared defaults to forbidden (least privilege:
    silence in the config means "not allowed", not "anything goes").

    `payload` is structured data an approved level-3 action's executor
    (`app.agents.core.executors`) will act on later — the handler's own
    closure never survives past this request, so anything a level-3 action
    needs at approval time must be in `payload`, not captured by `fn` in
    `ProposedActionGate.execute`.
    """
    level = agent.autonomy.get(action_type, FORBIDDEN_LEVEL)

    should_execute: bool
    notify_on_success = False

    if level == FORBIDDEN_LEVEL:
        decision = "denied"
        should_execute = False
    elif level == APPROVAL_LEVEL:
        decision = "pending_approval"
        should_execute = False
    elif level == 0:
        decision = "informed"
        should_execute = True
    elif level in (1, 2):
        should_execute = agent.mode == "live"
        decision = "executed" if should_execute else "simulated"
        notify_on_success = level == 2
    else:
        raise UnknownAutonomyLevelError(f"unknown autonomy level: {level!r}")

    proposed_action = ProposedAction(
        run_id=run.id,
        action_type=action_type,
        payload_summary=payload_summary,
        payload=payload,
        autonomy_level=level,
        decision=decision,
    )
    session.add(proposed_action)
    session.commit()
    session.refresh(proposed_action)

    if decision == "pending_approval":
        now = get_datetime_utc()
        approval = Approval(
            proposed_action_id=proposed_action.id,
            expires_at=now + timedelta(hours=DEFAULT_APPROVAL_EXPIRY_HOURS),
        )
        session.add(approval)
        session.commit()

    return ProposedActionGate(
        session,
        agent,
        run,
        proposed_action,
        should_execute=should_execute,
        notify_on_success=notify_on_success,
    )
