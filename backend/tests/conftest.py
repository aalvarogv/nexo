from collections.abc import Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.agents.models import Department
from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import Task, User
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers

# The `client` fixture below runs the app's lifespan (it uses `TestClient`
# as a context manager), which would start a real background scheduler if
# a developer's local `.env` has `ENABLE_AGENT_SCHEDULER=true`. Tests must
# never do that, regardless of local settings.
settings.ENABLE_AGENT_SCHEDULER = False


class BlockedNetworkCallError(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _block_real_network_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may reach the real network — every provider that calls out
    (Meteo's Open-Meteo client, the LLM providers, Telegram) is meant to
    be mocked at its own call site instead, the way `tests/agents/meteo`
    already does with `patch.object(client, "_request", ...)`.

    `TestClient` goes through `httpx.ASGITransport`, not this one, so the
    `client` fixture is unaffected.
    """

    def _blocked(*_args: Any, **_kwargs: Any) -> None:
        raise BlockedNetworkCallError(
            "A test tried to make a real network call via httpx. Mock the "
            "call site instead of letting it reach httpx.HTTPTransport."
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _blocked)


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    with Session(engine) as session:
        init_db(session)
        yield session
        # Deleting departments cascades to their agents, runs and steps.
        statement = delete(Department)
        session.execute(statement)
        statement = delete(Task)
        session.execute(statement)
        statement = delete(User)
        session.execute(statement)
        session.commit()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
