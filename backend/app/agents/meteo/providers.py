"""The MET Norway fallback (ADR 0019): used only when Open-Meteo itself
returns 429, and only once per run. Locationforecast 2.0's response
shape (a timeseries of instant/period values) is entirely different from
Open-Meteo's `current`/`daily`/`hourly` arrays, so it gets its own
normalisation straight into `MeteoSnapshot`, kept out of
`app.agents.meteo.normalise` on purpose.
"""

from collections import defaultdict
from datetime import date as date_type
from datetime import datetime
from typing import Any

import httpx

from app.agents.core.errors import RetryableFetchError
from app.agents.meteo.schemas import (
    CurrentConditions,
    DailyForecast,
    HourlyForecast,
    LocationConfig,
    MeteoSnapshot,
)

FORECAST_URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
TIMEOUT_SECONDS = 10.0
# Required: a generic/missing User-Agent gets a 403 (ADR 0019).
USER_AGENT = "Nexo/1.0 github.com/aalvarogv/nexo"

# MET Norway's symbol codes (stripped of their "_day"/"_night"/
# "_polartwilight" suffix) mapped onto a representative WMO weather code
# — the same vocabulary `weather_code` already uses for Open-Meteo, so
# nothing downstream (icon mapping, etc.) needs to know which provider
# answered. Approximate by design: MET Norway's own taxonomy is finer
# than WMO's.
_SYMBOL_TO_WMO: dict[str, int] = {
    "clearsky": 0,
    "fair": 1,
    "partlycloudy": 2,
    "cloudy": 3,
    "fog": 45,
    "lightrain": 51,
    "lightrainshowers": 80,
    "rain": 61,
    "rainshowers": 80,
    "heavyrain": 65,
    "heavyrainshowers": 82,
    "lightrainandthunder": 95,
    "rainandthunder": 95,
    "heavyrainandthunder": 97,
    "lightrainshowersandthunder": 95,
    "rainshowersandthunder": 95,
    "heavyrainshowersandthunder": 97,
    "lightsleet": 51,
    "lightsleetshowers": 80,
    "sleet": 57,
    "sleetshowers": 80,
    "heavysleet": 67,
    "heavysleetshowers": 82,
    "lightsleetandthunder": 95,
    "sleetandthunder": 95,
    "heavysleetandthunder": 97,
    "lightsnow": 71,
    "lightsnowshowers": 85,
    "snow": 73,
    "snowshowers": 85,
    "heavysnow": 75,
    "heavysnowshowers": 86,
    "lightsnowandthunder": 95,
    "snowandthunder": 95,
    "heavysnowandthunder": 97,
}
_DEFAULT_WMO_CODE = 3  # overcast — a safe default for an unmapped symbol


def _weather_code(symbol_code: str) -> int:
    base = symbol_code.removesuffix("_day").removesuffix("_night")
    base = base.removesuffix("_polartwilight")
    return _SYMBOL_TO_WMO.get(base, _DEFAULT_WMO_CODE)


def fetch_met_norway_forecast(location: LocationConfig) -> dict[str, Any]:
    """One attempt, same shape of error handling as Open-Meteo's own
    `client.fetch_forecast` — a transient failure here means the overall
    run still fails (`app.agents.meteo.client`), it just also tried the
    fallback first."""
    params = {"lat": location.latitude, "lon": location.longitude}
    headers = {"User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as http_client:
            response = http_client.get(FORECAST_URL, params=params, headers=headers)
            response.raise_for_status()
            forecast: dict[str, Any] = response.json()
            return forecast
    except httpx.HTTPStatusError as error:
        raise RetryableFetchError(
            f"MET Norway returned {error.response.status_code}"
        ) from error
    except httpx.HTTPError as error:
        raise RetryableFetchError(f"MET Norway request failed: {error}") from error


def _period_block(
    entry_data: dict[str, Any], key: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    block = entry_data.get(key) or {}
    return block.get("summary") or {}, block.get("details") or {}


def normalise_met_norway_forecast(
    raw: dict[str, Any], location: LocationConfig
) -> MeteoSnapshot:
    timeseries: list[dict[str, Any]] = raw["properties"]["timeseries"]

    first_instant = timeseries[0]["data"]["instant"]["details"]
    first_summary, _ = _period_block(timeseries[0]["data"], "next_1_hours")
    if not first_summary:
        first_summary, _ = _period_block(timeseries[0]["data"], "next_6_hours")
    current = CurrentConditions(
        temperature_c=first_instant["air_temperature"],
        # MET Norway's basic feed has no "feels like" figure — the air
        # temperature is the closest available stand-in.
        apparent_temperature_c=first_instant["air_temperature"],
        weather_code=_weather_code(first_summary.get("symbol_code", "cloudy")),
    )

    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in timeseries:
        day_key = entry["time"][:10]
        by_date[day_key].append(entry)

    days: list[DailyForecast] = []
    for day_key in sorted(by_date)[:3]:
        entries = by_date[day_key]
        temperatures = [
            e["data"]["instant"]["details"]["air_temperature"] for e in entries
        ]
        precipitation_total = 0.0
        precipitation_probability_max = 0.0
        symbol_codes: list[str] = []
        hourly: list[HourlyForecast] = []

        for entry in entries:
            data = entry["data"]
            hourly_summary, hourly_details = _period_block(data, "next_1_hours")
            if hourly_summary:
                # Only entries with hourly granularity become `hourly`
                # points — the later part of a 3-day window may only
                # have 6-hourly data, which still feeds the daily
                # aggregate below but isn't precise enough to show hour
                # by hour.
                hourly.append(
                    HourlyForecast(
                        time=datetime.fromisoformat(entry["time"]),
                        temperature_c=data["instant"]["details"]["air_temperature"],
                        apparent_temperature_c=data["instant"]["details"][
                            "air_temperature"
                        ],
                        precipitation_probability_pct=hourly_details.get(
                            "probability_of_precipitation", 0.0
                        ),
                        precipitation_mm=hourly_details.get(
                            "precipitation_amount", 0.0
                        ),
                        weather_code=_weather_code(
                            hourly_summary.get("symbol_code", "cloudy")
                        ),
                    )
                )
                precipitation_total += hourly_details.get("precipitation_amount", 0.0)
                symbol_codes.append(hourly_summary.get("symbol_code", "cloudy"))
                precipitation_probability_max = max(
                    precipitation_probability_max,
                    hourly_details.get("probability_of_precipitation", 0.0),
                )
            else:
                # No hourly block for this entry: fall back to the wider
                # period for the daily aggregate only.
                period_summary, period_details = _period_block(data, "next_6_hours")
                if not period_summary:
                    period_summary, period_details = _period_block(
                        data, "next_12_hours"
                    )
                precipitation_total += period_details.get("precipitation_amount", 0.0)
                if period_summary:
                    symbol_codes.append(period_summary.get("symbol_code", "cloudy"))
                precipitation_probability_max = max(
                    precipitation_probability_max,
                    period_details.get("probability_of_precipitation", 0.0),
                )

        # The symbol code seen most often that day stands in for the
        # day's own weather_code — ties keep the first one seen.
        day_symbol = (
            max(set(symbol_codes), key=symbol_codes.count) if symbol_codes else "cloudy"
        )

        days.append(
            DailyForecast(
                date=date_type.fromisoformat(day_key),
                temperature_min_c=min(temperatures),
                temperature_max_c=max(temperatures),
                # Same stand-in as `current` above.
                apparent_temperature_min_c=min(temperatures),
                apparent_temperature_max_c=max(temperatures),
                precipitation_total_mm=round(precipitation_total, 1),
                precipitation_probability_max_pct=precipitation_probability_max,
                weather_code=_weather_code(day_symbol),
                hourly=hourly,
            )
        )

    return MeteoSnapshot(
        location=location, current=current, days=days, provider="met-norway"
    )
