"""Action-executor registry.

A level-3 action's real side effect can't live in the handler's own
closure (the `fn` passed to `ProposedActionGate.execute`): that closure
only exists for the lifetime of the request that proposed the action, and
approval can come hours or days later, in a different request. So a
level-3 action type is registered here instead — its executor runs the
real effect from the proposed action's stored `payload`
(`app.agents.core.approvals.decide_approval` calls it), not from a
closure. See docs/decisions/0008-approvals.md.
"""

from collections.abc import Callable

from sqlmodel import Session

from app.agents.models import Agent, AgentRun, ProposedAction

ActionExecutor = Callable[[Session, Agent, AgentRun, ProposedAction], None]

_executors: dict[str, ActionExecutor] = {}


class DuplicateActionExecutorError(ValueError):
    pass


def register_action_executor(
    action_type: str,
) -> Callable[[ActionExecutor], ActionExecutor]:
    def decorator(fn: ActionExecutor) -> ActionExecutor:
        if action_type in _executors:
            raise DuplicateActionExecutorError(action_type)
        _executors[action_type] = fn
        return fn

    return decorator


def get_action_executor(action_type: str) -> ActionExecutor | None:
    return _executors.get(action_type)
