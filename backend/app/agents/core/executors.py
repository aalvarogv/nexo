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
from functools import cache
from typing import Any

from pydantic import BaseModel
from sqlmodel import Session

from app.agents.core.llm import Sensitivity
from app.agents.models import Agent, AgentRun, Approval, ProposedAction

ActionExecutor = Callable[[Session, Agent, AgentRun, ProposedAction], None]
# Runs whenever an approval of this action type reaches a final status
# (approved, rejected, expired, failed), in the same transaction as that
# status, after the executor if there was one. Like executors, it must
# never commit. Used to drop data that may only exist while an approval is
# pending (e.g. Pat's draft text, ADR 0015).
ResolutionHook = Callable[[Session, ProposedAction, Approval], None]

_executors: dict[str, ActionExecutor] = {}
_payload_models: dict[str, type[BaseModel]] = {}
_sensitivity: dict[str, Sensitivity] = {}
_resolution_hooks: dict[str, ResolutionHook] = {}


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
        if payload_model is not None:
            _check_payload_model(action_type, payload_model)
        _executors[action_type] = fn
        if payload_model is not None:
            _payload_models[action_type] = payload_model
        if sensitivity is not None:
            _sensitivity[action_type] = sensitivity
        return fn

    return decorator


def register_resolution_hook(
    action_type: str,
) -> Callable[[ResolutionHook], ResolutionHook]:
    def decorator(fn: ResolutionHook) -> ResolutionHook:
        if action_type in _resolution_hooks:
            raise DuplicateActionExecutorError(f"{action_type} (resolution hook)")
        _resolution_hooks[action_type] = fn
        return fn

    return decorator


def get_resolution_hook(action_type: str) -> ResolutionHook | None:
    return _resolution_hooks.get(action_type)


def get_action_executor(action_type: str) -> ActionExecutor | None:
    return _executors.get(action_type)


def get_payload_model(action_type: str) -> type[BaseModel] | None:
    return _payload_models.get(action_type)


def get_payload_schema(action_type: str) -> dict[str, Any] | None:
    model = get_payload_model(action_type)
    return _schema_of(model) if model is not None else None


@cache
def _schema_of(model: type[BaseModel]) -> dict[str, Any]:
    # Generating a JSON Schema isn't free and every inbox row needs one;
    # models are immutable once registered, so once per model is enough.
    return model.model_json_schema()


def get_action_sensitivity(action_type: str) -> Sensitivity | None:
    return _sensitivity.get(action_type)


class InvalidPayloadModelError(ValueError):
    pass


def read_only_fields(model: type[BaseModel]) -> set[str]:
    """Top-level fields marked `json_schema_extra={"readOnly": True}`, by
    field name (the name `model_dump` uses, which is what edits are
    compared on). Read-only markers inside nested models aren't
    supported: payload models are flat by design (the inbox form only
    renders flat fields).
    """
    return {
        name
        for name, field in model.model_fields.items()
        if isinstance(field.json_schema_extra, dict)
        and field.json_schema_extra.get("readOnly") is True
    }


def _check_payload_model(action_type: str, model: type[BaseModel]) -> None:
    # An alias would make the schema (what the form edits) and the dump
    # (what's compared and executed) disagree on a read-only field's key,
    # silently disabling the check — refused at registration instead.
    for name in read_only_fields(model):
        field = model.model_fields[name]
        if field.alias not in (None, name) or field.validation_alias is not None:
            raise InvalidPayloadModelError(
                f"{action_type}: read-only field {name!r} can't have an alias"
            )
