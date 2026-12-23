"""The owner's public GitHub activity: read-only, no token, for any
agent that wants it as a content source (today: Mourinho; the roadmap
also names Lisa's weekly review). Off by default — `MockGithubSource`
is used until `GITHUB_ACTIVITY_USERNAME` is set.

GitHub's public events API needs no key but caps unauthenticated
callers at 60 requests/hour per IP: cached in-process per username,
with a couple of short backoff retries on a 403 (rate-limited) or 5xx —
good manners for a once-a-week caller today, not a guarantee against a
burst from every agent that ends up using this later.
"""

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.core.config import settings

GITHUB_API_URL = "https://api.github.com"
TIMEOUT_SECONDS = 15
CACHE_TTL_SECONDS = 3600
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1.0, 3.0)
MAX_EVENTS = 30

# Which event types read as a personal "win" worth a post, and how to
# describe one. Stars, forks and comments on someone else's repo aren't
# the owner's own activity in the way a push or a merged PR is.
_EVENT_FORMATS: dict[str, str] = {
    "PushEvent": "pushed to",
    "PullRequestEvent": "opened or updated a pull request on",
    "CreateEvent": "created",
}


class GithubActivityError(Exception):
    """A real source failed. The message never carries a token (there is
    none) or the full response body."""


@dataclass
class GithubEvent:
    id: str
    repo: str
    created_at: datetime
    summary: str


class GithubActivitySource(Protocol):
    def recent_events(self, username: str) -> list[GithubEvent]: ...


_MOCK_EVENTS: tuple[tuple[str, str], ...] = (
    ("PushEvent", "nexo"),
    ("PullRequestEvent", "nexo"),
)


class MockGithubSource:
    """6 synthetic events at an invented `.example`-style repo, like
    Florentino's `MockOfferSource` — new ids each call so tests that run
    more than once don't collide on `post_source`'s uniqueness."""

    def recent_events(self, username: str) -> list[GithubEvent]:
        now = datetime.now(UTC)
        return [
            GithubEvent(
                id=f"mock-{username}-{index}-{int(now.timestamp())}",
                repo=repo,
                created_at=now,
                summary=f"{_EVENT_FORMATS[event_type]} {username}/{repo}",
            )
            for index, (event_type, repo) in enumerate(_MOCK_EVENTS)
        ]


class PublicGithubSource:
    """`GET api.github.com/users/{username}/events/public` — no auth."""

    _cache: dict[str, tuple[float, list[GithubEvent]]] = {}

    def recent_events(self, username: str) -> list[GithubEvent]:
        cached = self._cache.get(username)
        if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
        events = self._fetch(username)
        self._cache[username] = (time.monotonic(), events)
        return events

    def _fetch(self, username: str) -> list[GithubEvent]:
        url = f"{GITHUB_API_URL}/users/{username}/events/public"
        last_error: Exception | None = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = httpx.get(
                    url,
                    headers={"Accept": "application/vnd.github+json"},
                    timeout=TIMEOUT_SECONDS,
                )
                if (
                    response.status_code in (403, 429) or response.status_code >= 500
                ) and attempt < MAX_ATTEMPTS - 1:
                    time.sleep(BACKOFF_SECONDS[attempt])
                    continue
                response.raise_for_status()
                data = response.json()
                break
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(BACKOFF_SECONDS[attempt])
        else:
            raise GithubActivityError(
                f"github failed: {type(last_error).__name__}"
            ) from None
        return self._parsed(data)

    def _parsed(self, data: Any) -> list[GithubEvent]:
        events = []
        for item in data if isinstance(data, list) else []:
            event_type = item.get("type")
            if event_type not in _EVENT_FORMATS:
                continue
            repo = (item.get("repo") or {}).get("name")
            created = item.get("created_at")
            event_id = item.get("id")
            if not (repo and created and event_id):
                continue
            try:
                created_at = datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=UTC
                )
            except ValueError:
                continue
            events.append(
                GithubEvent(
                    id=str(event_id),
                    repo=repo,
                    created_at=created_at,
                    summary=f"{_EVENT_FORMATS[event_type]} {repo}",
                )
            )
            if len(events) >= MAX_EVENTS:
                break
        return events


def configured_source() -> GithubActivitySource:
    if settings.GITHUB_ACTIVITY_USERNAME:
        return PublicGithubSource()
    return MockGithubSource()
