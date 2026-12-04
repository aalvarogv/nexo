import time
from typing import Any

import httpx

from app.agents.meteo.schemas import LocationConfig

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDS = 10.0
MAX_ATTEMPTS = 3  # 1 initial attempt + 2 retries, per docs/agents/meteo.md
RETRY_BACKOFF_SECONDS = 1.0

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


def fetch_forecast(location: LocationConfig) -> dict[str, Any]:
    last_error: httpx.HTTPError | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            return _request(location)
        except httpx.HTTPError as error:
            last_error = error
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
    assert last_error is not None
    raise last_error
