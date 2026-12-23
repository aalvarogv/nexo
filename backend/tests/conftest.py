from collections.abc import Generator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import PostgresDsn
from sqlalchemy import text
from sqlmodel import Session

from app.core.config import settings
from tests.utils.test_database import (
    UnsafeTestDatabaseError,
    assert_safe_test_database,
    derive_test_database_url,
    recreate_database,
)

# The suite never touches the development database. Before anything
# builds the app's engine (app.core.db, app.main — imported below), point
# DATABASE_URL at a dedicated test database, refuse to go on unless it is
# clearly a test one, and recreate it from scratch. Module level, not a
# fixture: the engine is created at import time.
_DEV_DATABASE_URL = str(settings.DATABASE_URL)
_TEST_DATABASE_URL = derive_test_database_url(
    _DEV_DATABASE_URL,
    str(settings.TEST_DATABASE_URL) if settings.TEST_DATABASE_URL else None,
)
assert_safe_test_database(_DEV_DATABASE_URL, _TEST_DATABASE_URL)
settings.DATABASE_URL = PostgresDsn(_TEST_DATABASE_URL)
recreate_database(_TEST_DATABASE_URL)

from app.core.db import engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.utils.user import authentication_token_from_email  # noqa: E402
from tests.utils.utils import get_superuser_token_headers  # noqa: E402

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
        # Belt and braces: whatever the URL said, check where we actually
        # are before the first write.
        current = session.exec(text("SELECT current_database()")).one()[0]  # type: ignore[call-overload]
        if not current.endswith("_test"):
            raise UnsafeTestDatabaseError(
                f"connected to {current!r}, not a test database — aborting"
            )
        init_db(session)
        yield session
        # No cleanup: the next run drops and recreates the database, and
        # leaving this run's rows in place helps debugging a failure.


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
