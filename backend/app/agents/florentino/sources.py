"""Where Florentino's job offers come from (ADR 0016).

Every real source is off until its environment variable is set; the mock
is used when none is. All real sources are documented public read APIs —
no scraping. Each call has a timeout and raises `OfferSourceError` on
failure (never an empty list that looks like "no offers").
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx

from app.agents.core.errors import SafeAgentError
from app.core.config import settings

TIMEOUT_SECONDS = 15
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
DESCRIPTION_MAX_CHARS = 5000
MAX_OFFERS_PER_SOURCE = 200
# Board/company slugs go into a URL path: nothing but slug characters.
_SLUG = re.compile(r"^[a-z0-9_-]{1,60}$")


class OfferSourceError(SafeAgentError):
    """A source failed. The message names the source, never a credential."""


@dataclass
class RawOffer:
    source: str
    source_id: str
    title: str
    company: str
    location: str | None
    remote: bool
    url: str | None
    description: str
    posted_at: datetime | None
    company_domain: str | None = None

    @property
    def source_key(self) -> str:
        source_id = self.source_id
        if len(source_id) > 200:  # hashed, so truncation can't collide
            source_id = hashlib.sha256(source_id.encode()).hexdigest()
        return f"{self.source}:{source_id}"


class OfferSource(Protocol):
    name: str

    def fetch(self) -> list[RawOffer]: ...


def plain_text(html: str) -> str:
    """Offer descriptions arrive as HTML: stored and shown as plain text."""
    text = _TAG.sub(" ", html)
    for entity, char in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " ")):
        text = text.replace(entity, char)
    return _SPACE.sub(" ", text).strip()[:DESCRIPTION_MAX_CHARS]


# (title, company, domain, location, remote, description)
_MOCK_OFFERS: tuple[tuple[str, str, str, str, bool, str], ...] = (
    (
        "Junior Data Scientist",
        "Clínica Analítica",
        "clinica-analitica.example",
        "Málaga",
        False,
        "Python, pandas and scikit-learn for clinical data. SQL. Spanish and "
        "English. Health or bioinformatics background valued.",
    ),
    (
        "Data Engineer",
        "Ruta Logística",
        "ruta-logistica.example",
        "Madrid",
        True,
        "Build pipelines with Python, Airflow and PostgreSQL. Docker. Two years "
        "of experience.",
    ),
    (
        "Senior Machine Learning Engineer",
        "Visión Retail",
        "vision-retail.example",
        "Barcelona",
        False,
        "Eight years of experience leading ML platforms. Kubernetes, Spark, Scala.",
    ),
    (
        "Bioinformatics Analyst",
        "Genómica Sur",
        "genomica-sur.example",
        "Sevilla",
        True,
        "NGS pipelines, Python, R, Nextflow. Bioinformatics degree. Linux.",
    ),
    (
        "Frontend Developer",
        "Tienda Rápida",
        "tienda-rapida.example",
        "Madrid",
        False,
        "React, TypeScript, CSS. E-commerce experience.",
    ),
    (
        "Data Analyst (internship)",
        "Banco Ejemplo",
        "bancoejemplo.example",
        "Málaga",
        False,
        "SQL, Excel, Power BI. Final-year students or recent graduates.",
    ),
)


class MockOfferSource:
    """Deterministic synthetic offers, ids derived from the ISO week so a
    re-run the same week finds nothing new. No network, no real company."""

    name = "mock"

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now

    def fetch(self) -> list[RawOffer]:
        now = self._now or datetime.now(UTC)
        week = f"{now.isocalendar().year}-W{now.isocalendar().week}"
        offers = []
        for index, (title, company, domain, location, remote, text) in enumerate(
            _MOCK_OFFERS
        ):
            digest = hashlib.sha256(f"{week}:{index}".encode()).hexdigest()[:16]
            offers.append(
                RawOffer(
                    source=self.name,
                    source_id=digest,
                    title=title,
                    company=company,
                    company_domain=domain,
                    location=location,
                    remote=remote,
                    url=f"https://{domain}/jobs/{digest}",
                    description=text,
                    posted_at=now - timedelta(days=index),
                )
            )
        return offers


def _get_json(url: str, source: str, params: dict[str, Any] | None = None) -> Any:
    try:
        response = httpx.get(url, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # Only the type: an Adzuna URL carries its key as a query parameter.
        raise OfferSourceError(f"{source} failed: {type(exc).__name__}") from None


def web_url(value: Any) -> str | None:
    """Third-party links are kept only if they are plain web links."""
    if isinstance(value, str) and value.lower().startswith(("https://", "http://")):
        return value[:1000]
    return None


def _jobs(items: Any) -> list[dict[str, Any]]:
    """Only dict entries, at most MAX_OFFERS_PER_SOURCE of them."""
    if not isinstance(items, list):
        return []
    return [i for i in items if isinstance(i, dict)][:MAX_OFFERS_PER_SOURCE]


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, int | float):  # Lever: epoch milliseconds
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


class GreenhouseSource:
    """Public job board API: GET /v1/boards/{token}/jobs?content=true."""

    name = "greenhouse"

    def __init__(self, board_tokens: list[str]) -> None:
        self._tokens = board_tokens

    def fetch(self) -> list[RawOffer]:
        offers: list[RawOffer] = []
        for token in self._tokens:
            data = _get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
                self.name,
                {"content": "true"},
            )
            for job in _jobs(data.get("jobs") if isinstance(data, dict) else None):
                location = (job.get("location") or {}).get("name")
                offers.append(
                    RawOffer(
                        source=self.name,
                        source_id=str(job.get("id")),
                        title=str(job.get("title", ""))[:255],
                        company=token,
                        location=location,
                        remote="remote" in (location or "").lower(),
                        url=web_url(job.get("absolute_url")),
                        description=plain_text(str(job.get("content", ""))),
                        posted_at=_parse_time(job.get("updated_at")),
                    )
                )
        return offers


class LeverSource:
    """Public postings API: GET /v0/postings/{company}?mode=json."""

    name = "lever"

    def __init__(self, companies: list[str]) -> None:
        self._companies = companies

    def fetch(self) -> list[RawOffer]:
        offers: list[RawOffer] = []
        for company in self._companies:
            data = _get_json(
                f"https://api.lever.co/v0/postings/{company}",
                self.name,
                {"mode": "json"},
            )
            for job in _jobs(data):
                categories = job.get("categories") or {}
                location = categories.get("location")
                offers.append(
                    RawOffer(
                        source=self.name,
                        source_id=str(job.get("id")),
                        title=str(job.get("text", ""))[:255],
                        company=company,
                        location=location,
                        remote=job.get("workplaceType") == "remote"
                        or "remote" in (location or "").lower(),
                        url=web_url(job.get("hostedUrl")),
                        description=plain_text(str(job.get("descriptionPlain", ""))),
                        posted_at=_parse_time(job.get("createdAt")),
                    )
                )
        return offers


class AdzunaSource:
    """GET /v1/api/jobs/es/search/1 — needs a free key (ADR 0016: its free
    tier is described as for evaluating the API; the owner decides)."""

    name = "adzuna"

    def __init__(self, app_id: str, app_key: str, what: str, where: str | None) -> None:
        self._params: dict[str, Any] = {
            "app_id": app_id,
            "app_key": app_key,
            "what": what,
            "results_per_page": 30,
            "content-type": "application/json",
        }
        if where:
            self._params["where"] = where

    def fetch(self) -> list[RawOffer]:
        data = _get_json(
            "https://api.adzuna.com/v1/api/jobs/es/search/1", self.name, self._params
        )
        offers: list[RawOffer] = []
        for job in _jobs(data.get("results") if isinstance(data, dict) else None):
            location = (job.get("location") or {}).get("display_name")
            offers.append(
                RawOffer(
                    source=self.name,
                    source_id=str(job.get("id")),
                    title=plain_text(str(job.get("title", "")))[:255],
                    company=str((job.get("company") or {}).get("display_name", ""))[
                        :255
                    ],
                    location=location,
                    remote="remote"
                    in plain_text(str(job.get("description", ""))).lower(),
                    url=web_url(job.get("redirect_url")),
                    description=plain_text(str(job.get("description", ""))),
                    posted_at=_parse_time(job.get("created")),
                )
            )
        return offers


def _csv(value: str | None) -> list[str]:
    """Comma-separated slugs; anything that isn't a plain slug is dropped."""
    slugs = [v.strip().lower() for v in (value or "").split(",")]
    return [s for s in slugs if _SLUG.match(s)]


def configured_offer_sources(search_terms: list[str]) -> list[OfferSource]:
    """The real sources the environment enables, or the mock if none."""
    sources: list[OfferSource] = []
    if boards := _csv(settings.FLORENTINO_GREENHOUSE_BOARDS):
        sources.append(GreenhouseSource(boards))
    if companies := _csv(settings.FLORENTINO_LEVER_COMPANIES):
        sources.append(LeverSource(companies))
    if settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY:
        sources.append(
            AdzunaSource(
                settings.ADZUNA_APP_ID,
                settings.ADZUNA_APP_KEY,
                " ".join(search_terms) or "data",
                settings.FLORENTINO_ADZUNA_WHERE,
            )
        )
    return sources or [MockOfferSource()]
