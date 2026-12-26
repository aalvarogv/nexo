from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.agents.core.errors import RetryableFetchError
from app.agents.meteo.providers import fetch_met_norway_forecast
from app.agents.meteo.schemas import LocationConfig

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDS = 10.0

CURRENT_FIELDS = "temperature_2m,apparent_temperature,weather_code"
DAILY_FIELDS = (
    "temperature_2m_max,temperature_2m_min,"
    "apparent_temperature_max,apparent_temperature_min,"
    "precipitation_sum,precipitation_probability_max,weather_code"
)
HOURLY_FIELDS = (
    "temperature_2m,apparent_temperature,"
    "precipitation_probability,precipitation,weather_code"
)


def _request(location: LocationConfig) -> dict[str, Any]:
    params: dict[str, str | float | int] = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "current": CURRENT_FIELDS,
        "daily": DAILY_FIELDS,
        "hourly": HOURLY_FIELDS,
        "timezone": location.timezone,
        "forecast_days": 3,
    }
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        response = client.get(FORECAST_URL, params=params)
        response.raise_for_status()
        forecast: dict[str, Any] = response.json()
        return forecast


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None  # an HTTP-date value — not worth parsing for a hint


@dataclass
class FetchResult:
    raw: dict[str, Any]
    provider: Literal["open-meteo", "met-norway"]


def fetch_forecast(location: LocationConfig) -> FetchResult:
    """One attempt against Open-Meteo. A timeout or connection error is
    transient, not a bug — retrying immediately would most likely hit
    the same problem again (a shared Render egress IP, not Nexo's own
    volume; see docs/agents/meteo.md), so the retry lives in the
    schedule itself instead (`retry_minutes`,
    `app.agents.core.scheduler.is_due`), one attempt roughly
    `retry_minutes` later unless the response's own `Retry-After` says
    otherwise.

    A 429 specifically also tries the MET Norway fallback once, in the
    same run (ADR 0019), before giving up — capping worst-case external
    calls per run at two, not an alternating chain. A timeout or
    connection error says nothing about whether MET Norway is also down,
    so only a 429 triggers it.
    """
    try:
        return FetchResult(raw=_request(location), provider="open-meteo")
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429:
            try:
                return FetchResult(
                    raw=fetch_met_norway_forecast(location),
                    provider="met-norway",
                )
            except RetryableFetchError:
                pass
        raise RetryableFetchError(
            f"Open-Meteo returned {error.response.status_code}",
            retry_after_seconds=_retry_after_seconds(error.response),
        ) from error
    except httpx.HTTPError as error:
        raise RetryableFetchError(f"Open-Meteo request failed: {error}") from error
