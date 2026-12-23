from typing import Any

import httpx
import pytest

from app.agents.core import github_activity
from app.agents.core.github_activity import (
    GithubActivityError,
    MockGithubSource,
    PublicGithubSource,
    configured_source,
)
from app.core.config import settings


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    # Class-level, like GdeltNewsSource's (news.py) — must survive across
    # instances, so it would otherwise leak between tests.
    PublicGithubSource._cache.clear()


def _fake_get(payload: Any, status: int = 200):  # type: ignore[no-untyped-def]
    def get(url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(status, json=payload, request=httpx.Request("GET", url))

    return get


def test_mock_source_returns_synthetic_events() -> None:
    events = MockGithubSource().recent_events("octocat")

    assert events
    assert all("octocat" in e.summary for e in events)


def test_configured_source_is_mock_when_no_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "GITHUB_ACTIVITY_USERNAME", None)

    assert isinstance(configured_source(), MockGithubSource)


def test_configured_source_is_public_when_username_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "GITHUB_ACTIVITY_USERNAME", "octocat")

    assert isinstance(configured_source(), PublicGithubSource)


def test_events_are_parsed_and_unknown_types_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        github_activity.httpx,
        "get",
        _fake_get(
            [
                {
                    "id": "1",
                    "type": "PushEvent",
                    "repo": {"name": "octocat/nexo"},
                    "created_at": "2027-01-01T10:00:00Z",
                },
                {
                    "id": "2",
                    "type": "WatchEvent",
                    "repo": {"name": "octocat/other"},
                    "created_at": "2027-01-01T10:00:00Z",
                },
                {
                    "id": "3",
                    "type": "PullRequestEvent",
                    "repo": {"name": "octocat/nexo"},
                    "created_at": "bad-date",
                },
            ]
        ),
    )

    events = PublicGithubSource().recent_events("octocat")

    assert [e.id for e in events] == ["1"]


def test_failure_raises_instead_of_returning_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(github_activity.httpx, "get", _fake_get({}, status=503))
    monkeypatch.setattr(github_activity.time, "sleep", lambda _seconds: None)

    with pytest.raises(GithubActivityError):
        PublicGithubSource().recent_events("octocat")


def test_a_rate_limit_retries_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    ok = _fake_get([])

    def flaky(url: str, **kwargs: Any) -> httpx.Response:
        calls["n"] += 1
        return (
            httpx.Response(403, request=httpx.Request("GET", url))
            if calls["n"] == 1
            else ok(url, **kwargs)
        )

    monkeypatch.setattr(github_activity.httpx, "get", flaky)
    monkeypatch.setattr(github_activity.time, "sleep", lambda _seconds: None)

    events = PublicGithubSource().recent_events("octocat")

    assert events == []
    assert calls["n"] == 2


def test_results_are_cached_per_username(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}

    def counting(url: str, **_kwargs: Any) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))

    monkeypatch.setattr(github_activity.httpx, "get", counting)

    source = PublicGithubSource()
    source.recent_events("octocat")
    source.recent_events("octocat")
    source.recent_events("other")

    assert calls["n"] == 2  # "octocat" only fetched once, cached on the second call
