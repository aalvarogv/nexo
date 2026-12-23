from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.api.routes import health
from app.core.config import Settings, settings
from app.models import HealthSample, get_datetime_utc

URL = f"{settings.API_V1_STR}/health"
TOKEN = "t" * 64


@pytest.fixture(autouse=True)
def _token(monkeypatch: pytest.MonkeyPatch, db: Session) -> Generator[None]:
    monkeypatch.setattr(settings, "HEALTH_INGEST_TOKEN", TOKEN)
    db.exec(delete(HealthSample))  # type: ignore[call-overload]
    db.commit()
    yield
    db.exec(delete(HealthSample))  # type: ignore[call-overload]
    db.commit()


def _post(
    client: TestClient, samples: list[dict[str, object]], token: str | None = TOKEN
):  # type: ignore[no-untyped-def]
    headers = {"X-Health-Token": token} if token else {}
    return client.post(f"{URL}/ingest", headers=headers, json={"samples": samples})


def _today() -> str:
    return get_datetime_utc().date().isoformat()


def test_samples_are_stored_and_a_resent_day_updates(
    client: TestClient, db: Session
) -> None:
    first = _post(client, [{"metric": "steps", "day": _today(), "value": 8000}])
    second = _post(
        client,
        [
            {"metric": "steps", "day": _today(), "value": 9500},
            {"metric": "sleep_minutes", "day": _today(), "value": 430},
        ],
    )

    assert first.json() == {"received": 1, "stored": 1, "updated": 0}
    assert second.json() == {"received": 2, "stored": 1, "updated": 1}
    steps = db.exec(select(HealthSample).where(HealthSample.metric == "steps")).one()
    assert steps.value == 9500


@pytest.mark.parametrize("token", [None, "wrong", "t" * 63])
def test_a_missing_or_wrong_token_is_refused(
    client: TestClient, token: str | None
) -> None:
    assert (
        _post(
            client, [{"metric": "steps", "day": _today(), "value": 1}], token
        ).status_code
        == 403
    )


def test_an_unset_token_disables_ingestion(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "HEALTH_INGEST_TOKEN", None)

    assert (
        _post(client, [{"metric": "steps", "day": _today(), "value": 1}]).status_code
        == 403
    )


def test_a_user_jwt_is_not_an_ingestion_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{URL}/ingest",
        headers=superuser_token_headers,
        json={"samples": [{"metric": "steps", "day": _today(), "value": 1}]},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "sample",
    [
        {"metric": "steps", "day": "2020-01-01", "value": 1},
        {"metric": "steps", "day": "2999-01-01", "value": 1},
        {"metric": "steps", "value": -5, "day": "today"},
        {"metric": "resting_heart_rate", "value": 900, "day": "today"},
        {"metric": "blood_glucose", "value": 5, "day": "today"},
        {"metric": "steps", "value": 5, "day": "today", "note": "extra"},
    ],
)
def test_implausible_or_unknown_samples_are_rejected(
    client: TestClient, sample: dict[str, object]
) -> None:
    if sample["day"] == "today":
        sample = {**sample, "day": _today()}

    assert _post(client, [sample]).status_code == 422


def test_batches_are_capped(client: TestClient) -> None:
    samples = [{"metric": "steps", "day": _today(), "value": 1}] * 501
    assert _post(client, samples).status_code == 422
    assert _post(client, []).status_code == 422


def test_the_daily_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health, "MAX_DAILY_SAMPLES", 1)
    assert (
        _post(client, [{"metric": "steps", "day": _today(), "value": 1}]).status_code
        == 200
    )

    response = _post(client, [{"metric": "hrv_ms", "day": _today(), "value": 40}])

    assert response.status_code == 429


def test_the_owner_can_read_recent_samples_and_others_cannot(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    old = (get_datetime_utc().date() - timedelta(days=30)).isoformat()
    _post(
        client,
        [
            {"metric": "steps", "day": _today(), "value": 1000},
            {"metric": "steps", "day": old, "value": 2000},
        ],
    )

    recent = client.get(f"{URL}/samples", headers=superuser_token_headers).json()
    assert [s["value"] for s in recent["data"]] == [1000]
    assert (
        client.get(f"{URL}/samples", headers=normal_user_token_headers).status_code
        == 403
    )
    assert client.get(f"{URL}/samples").status_code == 401


def test_a_non_ascii_token_is_a_plain_refusal(client: TestClient) -> None:
    response = client.post(
        f"{URL}/ingest",
        headers={"X-Health-Token": "é".encode("latin-1")},  # type: ignore[dict-item]
        json={"samples": [{"metric": "steps", "day": _today(), "value": 1}]},
    )
    assert response.status_code == 403


@pytest.mark.parametrize("token", ["short", "changethis"])
def test_a_weak_health_token_is_refused_at_startup(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    monkeypatch.setenv("HEALTH_INGEST_TOKEN", token)
    with pytest.raises(ValueError, match="HEALTH_INGEST_TOKEN"):
        Settings()  # type: ignore[call-arg]
