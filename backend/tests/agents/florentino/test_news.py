from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.agents.florentino import news
from app.agents.florentino.news import (
    Article,
    GdeltNewsSource,
    MockNewsSource,
    NewsSourceError,
    build_points,
    categorise,
    company_key,
    is_about,
)

NOW = datetime(2027, 1, 8, 9, tzinfo=UTC)


def _article(
    title: str, days: int = 5, url: str = "https://news.example/x", text: str = ""
) -> Article:
    return Article(
        title=title, url=url, published_at=NOW - timedelta(days=days), text=text
    )


def test_company_key_folds_accents_and_legal_suffixes() -> None:
    assert company_key("Clínica Analítica S.L.") == "clinica analitica"
    assert company_key("ACME, Inc.") == "acme"


def test_negative_signals_win_over_positive_keywords() -> None:
    assert categorise("Acme faces lawsuit after it raised funding") == "controversy"
    assert categorise("Acme raises Series B") == "funding"
    assert categorise("Acme opens a new office") is None


def test_an_ambiguous_name_needs_context_or_the_domain() -> None:
    article = _article("Ruta announces job cuts", text="Travel guide")

    assert not is_about(article, "Ruta", None, ["logistics"])
    assert is_about(article, "Ruta", None, ["travel"])
    assert is_about(
        _article("New CEO", url="https://ruta.example/p"), "Ruta", "ruta.example"
    )
    # A longer word containing the name is not the name.
    assert not is_about(_article("Marítima acquires"), "Mar", None, ["acquires"])


def test_points_are_built_only_from_articles_and_never_copy_them() -> None:
    articles = [
        _article("Acme raises Series A", 10, "https://a.example/1", "Acme Madrid"),
        _article(
            "Acme raises Series A", 11, "https://a.example/1", "Acme Madrid"
        ),  # dup url
        _article("Acme fined over a breach", 200, "https://a.example/2", "Acme Madrid"),
    ]

    points = build_points(articles, "Acme", domain=None, context=["Madrid"], now=NOW)

    assert [p.category for p in points] == ["funding"]
    assert points[0].source_domain == "a.example"
    assert "Series A" not in points[0].point
    assert build_points([], "Acme", domain=None, context=[], now=NOW) == []


def test_mock_news_only_knows_the_mock_companies() -> None:
    source = MockNewsSource(now=NOW)

    assert source.search("Ruta Logística")
    assert source.search("Someone Real") == []


def _fake_get(payload: Any, status: int = 200):  # type: ignore[no-untyped-def]
    def get(url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(status, json=payload, request=httpx.Request("GET", url))

    return get


def test_gdelt_articles_are_parsed_and_bad_rows_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        news.httpx,
        "get",
        _fake_get(
            {
                "articles": [
                    {
                        "title": "Acme raises",
                        "url": "https://n.example/1",
                        "seendate": "20270101T100000Z",
                    },
                    {
                        "title": "bad date",
                        "url": "https://n.example/2",
                        "seendate": "yesterday",
                    },
                    {
                        "title": "bad url",
                        "url": "javascript:alert(1)",
                        "seendate": "20270101T100000Z",
                    },
                ]
            }
        ),
    )

    articles = GdeltNewsSource().search("Acme")

    assert [a.url for a in articles] == ["https://n.example/1"]


def test_gdelt_failure_raises_instead_of_returning_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(news.httpx, "get", _fake_get({}, status=503))

    with pytest.raises(NewsSourceError):
        GdeltNewsSource().search("Acme")
