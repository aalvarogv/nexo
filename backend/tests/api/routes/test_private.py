import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents.models import AgentRun
from app.core.config import settings
from app.models import User
from tests.utils.agent import create_test_agent


def test_create_user(client: TestClient, db: Session) -> None:
    r = client.post(
        f"{settings.API_V1_STR}/private/users/",
        json={
            "email": "pollo@listo.com",
            "password": "password123",
            "full_name": "Pollo Listo",
        },
    )

    assert r.status_code == 200

    data = r.json()

    user = db.exec(select(User).where(User.id == data["id"])).first()

    assert user
    assert user.email == "pollo@listo.com"
    assert user.full_name == "Pollo Listo"


def test_seed_agent_run(client: TestClient, db: Session) -> None:
    agent = create_test_agent(db)

    r = client.post(
        f"{settings.API_V1_STR}/private/agents/{agent.slug}/seed-run",
        json={"output": {"fixture": "forecast"}},
    )

    assert r.status_code == 200
    run = db.exec(select(AgentRun).where(AgentRun.agent_id == agent.id)).one()
    assert run.status == "succeeded"
    assert run.output == {"fixture": "forecast"}


def test_seed_agent_run_unknown_slug(client: TestClient) -> None:
    r = client.post(
        f"{settings.API_V1_STR}/private/agents/does-not-exist/seed-run",
        json={"output": {}},
    )
    assert r.status_code == 404


def test_private_router_not_mounted_outside_development(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    `app.api.main` only mounts `private.router` when `FASTAPI_ENV ==
    "development"` (see that module). Production never sets it, so this
    reloads that module under a production-like setting and checks the
    seed-run route doesn't exist at all, rather than trusting the `if`.
    """
    import app.api.main as api_main

    monkeypatch.setattr(settings, "FASTAPI_ENV", None)
    importlib.reload(api_main)
    try:
        production_app = FastAPI()
        production_app.include_router(api_main.api_router, prefix=settings.API_V1_STR)
        with TestClient(production_app) as production_client:
            response = production_client.post(
                f"{settings.API_V1_STR}/private/agents/meteo/seed-run",
                json={"output": {}},
            )
        assert response.status_code == 404
    finally:
        importlib.reload(api_main)
