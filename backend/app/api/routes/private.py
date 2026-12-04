from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.agents.models import Agent, AgentRun
from app.api.deps import SessionDep
from app.core.security import get_password_hash
from app.models import (
    User,
    UserPublic,
    get_datetime_utc,
)

router = APIRouter(tags=["private"], prefix="/private")


class PrivateUserCreate(BaseModel):
    email: str
    password: str
    full_name: str
    is_verified: bool = False


@router.post("/users/", response_model=UserPublic)
def create_user(user_in: PrivateUserCreate, session: SessionDep) -> Any:
    """
    Create a new user.
    """

    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
    )

    session.add(user)
    session.commit()

    return user


class PrivateAgentRunCreate(BaseModel):
    output: dict[str, Any]


@router.post("/agents/{slug}/seed-run")
def seed_agent_run(
    slug: str, run_in: PrivateAgentRunCreate, session: SessionDep
) -> Any:
    """
    Seed a succeeded run with a fixed output, so e2e tests can render an
    agent's data without ever calling the real third-party API it fetches
    from (see docs/decisions/0002-weather-endpoint-as-temporary-bridge.md).
    """
    agent = session.exec(select(Agent).where(Agent.slug == slug)).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    run = AgentRun(
        agent_id=agent.id,
        trigger="manual",
        status="succeeded",
        finished_at=get_datetime_utc(),
        output=run_in.output,
    )
    session.add(run)
    session.commit()

    return {"ok": True}
