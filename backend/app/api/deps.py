import secrets
from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models import TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)
scheduler_token_header = APIKeyHeader(name="X-Scheduler-Token", auto_error=False)
worker_token_header = APIKeyHeader(name="X-Worker-Token", auto_error=False)
health_token_header = APIKeyHeader(name="X-Health-Token", auto_error=False)


def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _token_matches(token: str | None, valid_token: str | None) -> bool:
    """Constant-time check; bytes, so a non-ASCII header is a plain
    mismatch (403) rather than compare_digest's TypeError (500)."""
    if not valid_token or not token:
        return False
    return secrets.compare_digest(token.encode(), valid_token.encode())


def verify_scheduler_token(
    token: Annotated[str | None, Depends(scheduler_token_header)],
) -> None:
    """Machine-to-machine auth for the GitHub Actions scheduled trigger.

    Deliberately separate from `CurrentUser`: no user JWT is involved, and
    an unset `AGENT_SCHEDULER_TOKEN` must never fall back to "open" access.
    """
    valid_token = settings.AGENT_SCHEDULER_TOKEN
    if not _token_matches(token, valid_token):
        raise HTTPException(status_code=403, detail="Invalid scheduler token")


SchedulerTokenDep = Annotated[None, Depends(verify_scheduler_token)]


def verify_worker_token(
    token: Annotated[str | None, Depends(worker_token_header)],
) -> None:
    """Machine-to-machine auth for the local Ollama worker (runs on the
    owner's own PC, not in Docker/Render) claiming and completing LlmJob
    rows. Separate token from AGENT_SCHEDULER_TOKEN: a different machine,
    a different credential to rotate independently.
    """
    valid_token = settings.AGENT_WORKER_TOKEN
    if not _token_matches(token, valid_token):
        raise HTTPException(status_code=403, detail="Invalid worker token")


WorkerTokenDep = Annotated[None, Depends(verify_worker_token)]


def verify_health_token(
    token: Annotated[str | None, Depends(health_token_header)],
) -> None:
    """Machine-to-machine auth for the owner's iOS Shortcut posting Apple
    Health totals. Its own token: it lives on a phone, so it is the one
    most likely to leak, and it can only write health samples.
    """
    valid_token = settings.HEALTH_INGEST_TOKEN
    if not _token_matches(token, valid_token):
        raise HTTPException(status_code=403, detail="Invalid health token")


HealthTokenDep = Annotated[None, Depends(verify_health_token)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user
