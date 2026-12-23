"""Executor for Florentino's level-3 status updates: runs only once the
owner approves it in the approvals inbox."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field
from sqlmodel import Session

from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import register_action_executor
from app.agents.florentino.agent import UPDATE_APPLICATION_STATUS
from app.agents.florentino.status import is_forward_move
from app.agents.models import Agent, AgentRun, JobApplication, ProposedAction
from app.models import get_datetime_utc


class ApplicationStatusPayload(BaseModel):
    application_id: uuid.UUID = Field(json_schema_extra={"readOnly": True})
    status: Literal["applied", "interview", "offer", "rejected"] = Field(
        title="New status"
    )


class ApplicationPreconditionError(ActionPreconditionError):
    pass


@register_action_executor(
    UPDATE_APPLICATION_STATUS, payload_model=ApplicationStatusPayload
)
def _execute_status_update(
    session: Session, _agent: Agent, _run: AgentRun, proposed_action: ProposedAction
) -> None:
    """Re-checks the application still exists and the move is still
    forward (the owner may have changed it by hand meanwhile). Doesn't
    commit."""
    payload = ApplicationStatusPayload.model_validate(proposed_action.payload or {})
    application = session.get(JobApplication, payload.application_id)
    if application is None:
        raise ApplicationPreconditionError("the application was deleted")
    if not is_forward_move(application.status, payload.status):
        raise ApplicationPreconditionError(
            f"the application is already '{application.status}'"
        )
    now = get_datetime_utc()
    application.status = payload.status
    application.last_contact_at = now
    application.updated_at = now
    session.add(application)
