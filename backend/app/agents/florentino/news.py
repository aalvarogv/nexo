"""Company news for Florentino's briefs (ADR 0016).

Every point is built by code from one retrieved article: its category,
date, source and link. The sentence is Florentino's own, from a template
per category — never the article's text, never a model's invention. No
article, no point: "No relevant news found in the last 90 days".
"""

import hashlib
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from app.agents.core.errors import SafeAgentError
from app.core.config import settings

WINDOW_DAYS = 90
MAX_POINTS = 5
TIMEOUT_SECONDS = 15
# GDELT needs no key, so this cache and the backoff below exist purely to
# be a polite caller, not to work around a documented limit (ADR 0016).
GDELT_CACHE_TTL_SECONDS = 6 * 3600
GDELT_MAX_ATTEMPTS = 3
GDELT_BACKOFF_SECONDS = (1.0, 3.0)

# Checked in this order: the first category whose pattern matches wins.
# Negative signals first, so a headline can't hide one behind a positive
# keyword ("faces lawsuit ... raised funding" is a controversy).
_CATEGORIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "layoffs",
        re.compile(
            r"\b(layoffs?|lay off|job cuts|despidos?|ERE|recortes? de plantilla)\b",
            re.I,
        ),
    ),
    (
        "controversy",
        re.compile(
            r"\b(lawsuit|fined?|investigation|scandal|data breach|demanda|multa|investigación|polémica|brecha)\b",
            re.I,
        ),
    ),
    (
        "acquisition",
        re.compile(
            r"\b(acquires?|acquired|acquisition|takeover|merger|adquiere|adquisición|compra de|fusión)\b",
            re.I,
        ),
    ),
    (
        "funding",
        re.compile(
            r"\b(raises?|funding|series [a-e]|investment round|ronda de financiación|levanta|capta)\b",
            re.I,
        ),
    ),
    (
        "contract",
        re.compile(
            r"\b(contract|wins? deal|awarded|partnership|contrato|adjudica|alianza)\b",
            re.I,
        ),
    ),
    (
        "leadership",
        re.compile(
            r"\b(appoints?|names? new|new ceo|steps down|resigns?|nombra|nuevo consejero delegado|dimite)\b",
            re.I,
        ),
    ),
)

_POINT_TEMPLATES = {
    "layoffs": "Reported job cuts — ask how the team you'd join was affected.",
    "acquisition": "Involved in an acquisition or merger — worth asking how it changes priorities.",
    "funding": "Raised new funding — a sign of growth plans you can ask about.",
    "contract": "Announced a new contract or partnership — a concrete project to mention.",
    "controversy": "Faced legal or public scrutiny — be aware of it, raise it carefully.",
    "leadership": "Changed leadership — ask how the new direction affects the role.",
}


class NewsSourceError(SafeAgentError):
    pass


@dataclass
class Article:
    title: str
    url: str
    published_at: datetime
    # The article text or snippet when the source gives one (GDELT doesn't).
    text: str = ""

    @property
    def domain(self) -> str:
        return urlparse(self.url).netloc.lower().removeprefix("www.")


@dataclass
class NewsPoint:
    category: str
    point: str
    headline: str
    url: str
    source_domain: str
    published_at: datetime


class NewsSource(Protocol):
    def search(self, company: str) -> list[Article]: ...


def company_key(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    folded = re.sub(
        r"\b(s\.?a\.?|s\.?l\.?|inc\.?|ltd\.?|gmbh|corp\.?)\b", "", folded.lower()
    )
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()[:255]


def categorise(title: str) -> str | None:
    for category, pattern in _CATEGORIES:
        if pattern.search(title):
            return category
    return None


def is_about(
    article: Article,
    company: str,
    domain: str | None = None,
    context: list[str] | None = None,
) -> bool:
    """Disambiguation. The company's own domain anywhere is enough. A
    multi-word name ("Clínica Analítica") is distinctive enough on its own.
    A one-word name is not — "Ruta" or "Mercury" are ordinary words — so it
    must come with a context word (city, sector, role) too."""
    haystack = f"{article.title}\n{article.text}\n{article.url}".lower()
    if domain and domain.lower().removeprefix("www.") in haystack:
        return True
    name = company_key(company)
    if not name or not re.search(
        r"(?<!\w)" + re.escape(name) + r"(?!\w)", company_key(haystack)
    ):
        return False
    if len(name.split()) >= 2:
        return True
    return any(c.lower() in haystack for c in (context or []) if c)


def build_points(
    articles: list[Article],
    company: str,
    *,
    domain: str | None,
    context: list[str],
    now: datetime,
) -> list[NewsPoint]:
    cutoff = now - timedelta(days=WINDOW_DAYS)
    points: list[NewsPoint] = []
    seen: set[str] = set()
    for article in sorted(articles, key=lambda a: a.published_at, reverse=True):
        if article.published_at < cutoff or article.url in seen:
            continue
        if not is_about(article, company, domain, context):
            continue
        category = categorise(article.title)
        if category is None:
            continue
        seen.add(article.url)
        points.append(
            NewsPoint(
                category=category,
                point=_POINT_TEMPLATES[category],
                headline=article.title[:300],
                url=article.url[:1000],
                source_domain=article.domain[:255],
                published_at=article.published_at,
            )
        )
        if len(points) == MAX_POINTS:
            break
    return points


class MockNewsSource:
    """Synthetic articles about the mock companies only — no network."""

    _ARTICLES: dict[str, list[tuple[str, int]]] = {
        "ruta logistica": [
            (
                "Ruta Logística raises Series B to expand its logistics data platform",
                12,
            ),
            ("Ruta Logística wins contract with a regional port authority", 40),
            ("Ruta del vino: the best wineries to visit this autumn", 5),
        ],
        "clinica analitica": [
            ("Clínica Analítica appoints new CEO from the health data sector", 20),
        ],
        "genomica sur": [
            ("Genómica Sur announces job cuts after losing a public tender", 30),
            ("Genómica Sur fined over a clinical data breach", 200),
        ],
    }

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now

    def search(self, company: str) -> list[Article]:
        now = self._now or datetime.now(UTC)
        key = company_key(company)
        articles = []
        for title, days_ago in self._ARTICLES.get(key, []):
            slug = hashlib.sha256(title.encode()).hexdigest()[:10]
            text = (
                "logistics Madrid"
                if key == "ruta logistica" and "vino" not in title
                else ""
            )
            articles.append(
                Article(
                    title=title,
                    url=f"https://news.example/{slug}",
                    published_at=now - timedelta(days=days_ago),
                    text=f"{company} {text} health data bioinformatics",
                )
            )
        return articles


class GdeltNewsSource:
    """GDELT DOC 2.0 article list. Enabled by default (ADR 0016): no key,
    and gdeltproject.org/about.html allows this use provided it's
    attributed — `CompanyBriefPublic.news_source` lets the UI show that
    credit and link next to any point this source produced.

    Results are cached in-process for `GDELT_CACHE_TTL_SECONDS` per
    company, and a 429 or 5xx gets a couple of short backoff retries
    before giving up — GDELT needs no key and documents no rate limit,
    so this is good manners, not a workaround for one."""

    URL = "https://api.gdeltproject.org/api/v2/doc/doc"

    # Class-level: one cache for the process, like the module-level
    # pattern elsewhere in this file, but per-instance state would just
    # be discarded every call since nothing holds a `GdeltNewsSource` on.
    _cache: dict[str, tuple[float, list[Article]]] = {}

    def search(self, company: str) -> list[Article]:
        key = company_key(company)
        cached = self._cache.get(key)
        if cached and time.monotonic() - cached[0] < GDELT_CACHE_TTL_SECONDS:
            return cached[1]
        articles = self._fetch(company)
        self._cache[key] = (time.monotonic(), articles)
        return articles

    def _fetch(self, company: str) -> list[Article]:
        params: dict[str, Any] = {
            "query": f'"{company}"',
            "mode": "ArtList",
            "format": "json",
            "maxrecords": 50,
            "timespan": f"{WINDOW_DAYS}d",
            "sort": "DateDesc",
        }
        last_error: Exception | None = None
        for attempt in range(GDELT_MAX_ATTEMPTS):
            try:
                response = httpx.get(self.URL, params=params, timeout=TIMEOUT_SECONDS)
                if (
                    response.status_code == 429 or response.status_code >= 500
                ) and attempt < GDELT_MAX_ATTEMPTS - 1:
                    time.sleep(GDELT_BACKOFF_SECONDS[attempt])
                    continue
                response.raise_for_status()
                data = response.json()
                break
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < GDELT_MAX_ATTEMPTS - 1:
                    time.sleep(GDELT_BACKOFF_SECONDS[attempt])
        else:
            raise NewsSourceError(
                f"gdelt failed: {type(last_error).__name__}"
            ) from None
        articles = []
        for item in data.get("articles", []) if isinstance(data, dict) else []:
            try:
                published = datetime.strptime(
                    str(item.get("seendate")), "%Y%m%dT%H%M%SZ"
                )
            except ValueError:
                continue
            url = str(item.get("url", ""))
            if not url.startswith(("https://", "http://")):
                continue
            articles.append(
                Article(
                    title=str(item.get("title", ""))[:300],
                    url=url,
                    published_at=published.replace(tzinfo=UTC),
                )
            )
        return articles


def configured_news_source() -> NewsSource:
    if settings.FLORENTINO_NEWS_SOURCE == "gdelt":
        return GdeltNewsSource()
    return MockNewsSource()
