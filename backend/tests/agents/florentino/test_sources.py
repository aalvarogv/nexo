from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from app.agents.florentino import sources
from app.agents.florentino.sources import (
    AdzunaSource,
    GreenhouseSource,
    LeverSource,
    MockOfferSource,
    OfferSourceError,
    configured_offer_sources,
    plain_text,
)
from app.core.config import settings


def _fake_get(payload: Any, status: int = 200):  # type: ignore[no-untyped-def]
    calls: list[str] = []

    def get(url: str, **_kwargs: Any) -> httpx.Response:
        calls.append(url)
        return httpx.Response(status, json=payload, request=httpx.Request("GET", url))

    get.calls = calls  # type: ignore[attr-defined]
    return get


def test_mock_offers_are_stable_within_a_week() -> None:
    monday = MockOfferSource(now=datetime(2027, 1, 4, tzinfo=UTC)).fetch()
    friday = MockOfferSource(now=datetime(2027, 1, 8, tzinfo=UTC)).fetch()
    next_week = MockOfferSource(now=datetime(2027, 1, 11, tzinfo=UTC)).fetch()

    assert [o.source_key for o in monday] == [o.source_key for o in friday]
    assert monday[0].source_key != next_week[0].source_key
    assert all(
        o.company_domain and o.company_domain.endswith(".example") for o in monday
    )


def test_plain_text_strips_html() -> None:
    assert plain_text("<p>Python &amp; <b>SQL</b></p>") == "Python & SQL"


def test_greenhouse_jobs_are_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_get(
        {
            "jobs": [
                {
                    "id": 42,
                    "title": "Data Analyst",
                    "location": {"name": "Remote - Spain"},
                    "absolute_url": "https://boards.example/42",
                    "content": "&lt;p&gt;SQL&lt;/p&gt;<p>Python</p>",
                    "updated_at": "2027-01-02T10:00:00-05:00",
                }
            ]
        }
    )
    monkeypatch.setattr(sources.httpx, "get", fake)

    [offer] = GreenhouseSource(["acme"]).fetch()

    assert offer.source_key == "greenhouse:42"
    assert offer.remote and offer.company == "acme"
    assert "Python" in offer.description
    assert fake.calls == ["https://boards-api.greenhouse.io/v1/boards/acme/jobs"]  # type: ignore[attr-defined]


def test_lever_postings_are_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sources.httpx,
        "get",
        _fake_get(
            [
                {
                    "id": "abc",
                    "text": "Data Engineer",
                    "categories": {"location": "Madrid"},
                    "workplaceType": "hybrid",
                    "hostedUrl": "https://jobs.example/abc",
                    "descriptionPlain": "Airflow",
                    "createdAt": 1798000000000,
                }
            ]
        ),
    )

    [offer] = LeverSource(["acme"]).fetch()

    assert offer.source_key == "lever:abc" and not offer.remote
    assert offer.posted_at is not None


def test_a_failing_source_never_leaks_its_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources.httpx, "get", _fake_get({}, status=401))

    with pytest.raises(OfferSourceError) as error:
        AdzunaSource("id-123", "secret-key-xyz", "data", None).fetch()

    assert "secret-key-xyz" not in str(error.value)


def test_the_mock_is_used_when_nothing_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "FLORENTINO_GREENHOUSE_BOARDS",
        "FLORENTINO_LEVER_COMPANIES",
        "ADZUNA_APP_ID",
    ):
        monkeypatch.setattr(settings, name, None)

    assert [s.name for s in configured_offer_sources([])] == ["mock"]

    monkeypatch.setattr(settings, "FLORENTINO_GREENHOUSE_BOARDS", "acme, beta ,")
    [source] = configured_offer_sources([])
    assert isinstance(source, GreenhouseSource)


def test_non_web_links_and_bad_entries_are_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sources.httpx,
        "get",
        _fake_get(
            {
                "jobs": [
                    "not a job",
                    {"id": 1, "title": "A", "absolute_url": "javascript:alert(1)"},
                ]
            }
        ),
    )

    [offer] = GreenhouseSource(["acme"]).fetch()

    assert offer.url is None


def test_only_plain_slugs_reach_a_url_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "FLORENTINO_LEVER_COMPANIES", None)
    monkeypatch.setattr(settings, "ADZUNA_APP_ID", None)
    monkeypatch.setattr(settings, "FLORENTINO_GREENHOUSE_BOARDS", "../admin, ok-co,a/b")

    [source] = configured_offer_sources([])

    assert isinstance(source, GreenhouseSource)
    assert source._tokens == ["ok-co"]


def test_httpx_never_logs_request_urls() -> None:
    import logging

    import app.utils  # noqa: F401  (configures logging)

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
