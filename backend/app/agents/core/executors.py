"""Action-executor registry.

A level-3 action's real side effect can't live in the handler's own
closure (the `fn` passed to `ProposedActionGate.execute`): that closure
only exists for the lifetime of the request that proposed the action, and
approval can come hours or days later, in a different request. So a
level-3 action type is registered here instead — its executor runs the
real effect from the proposed action's stored `payload`
(`app.agents.core.approvals.decide_approval` calls it), not from a
closure. See docs/decisions/0008-approvals.md.

An action type may also declare a Pydantic `payload_model`: the contract
its executor relies on. It is what lets the owner edit a payload before
approving — the edit is validated against it (and its JSON Schema drives
the inbox's edit form). An action type without one can still be approved
or rejected, just not edited. A field marked read-only in that model
(`Field(json_schema_extra={"readOnly": True})`, e.g. the agent an action
targets) can be shown but never changed by an edit.

Executors run inside `decide_approval`'s transaction and must never
commit (or roll back) the session themselves: the effect and the
approval's final status are committed together, or not at all. An
executor re-checks its own preconditions at execution time and raises
if they no longer hold — the approval then ends as "failed".
"""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlmodel import Session

from app.agents.core.llm import Sensitivity
from app.agents.models import Agent, AgentRun, ProposedAction

ActionExecutor = Callable[[Session, Agent, AgentRun, ProposedAction], None]

_executors: dict[str, ActionExecutor] = {}
_payload_models: dict[str, type[BaseModel]] = {}
_sensitivity: dict[str, Sensitivity] = {}


class DuplicateActionExecutorError(ValueError):
    pass


def register_action_executor(
    action_type: str,
    *,
    payload_model: type[BaseModel] | None = None,
    sensitivity: Sensitivity | None = None,
) -> Callable[[ActionExecutor], ActionExecutor]:
    """`sensitivity` overrides the agent's own data sensitivity for this
    action type (see `app.agents.core.notifications.notification_sensitivity`).
    """

    def decorator(fn: ActionExecutor) -> ActionExecutor:
        if action_type in _executors:
            raise DuplicateActionExecutorError(action_type)
        _executors[action_type] = fn
        if payload_model is not None:
            _payload_models[action_type] = payload_model
        if sensitivity is not None:
            _sensitivity[action_type] = sensitivity
        return fn

    return decorator


def get_action_executor(action_type: str) -> ActionExecutor | None:
    return _executors.get(action_type)


def get_payload_model(action_type: str) -> type[BaseModel] | None:
    return _payload_models.get(action_type)


def get_payload_schema(action_type: str) -> dict[str, Any] | None:
    model = get_payload_model(action_type)
    return model.model_json_schema() if model is not None else None


def get_action_sensitivity(action_type: str) -> Sensitivity | None:
    return _sensitivity.get(action_type)


def read_only_fields(model: type[BaseModel]) -> set[str]:
    properties = model.model_json_schema().get("properties", {})
    return {
        name
        for name, prop in properties.items()
        if isinstance(prop, dict) and prop.get("readOnly") is True
    }
