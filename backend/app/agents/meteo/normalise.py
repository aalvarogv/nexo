from datetime import date as date_type
from datetime import datetime
from typing import Any

from app.agents.meteo.schemas import (
    CurrentConditions,
    DailyForecast,
    HourlyForecast,
    LocationConfig,
    MeteoSnapshot,
)


def normalise_forecast(raw: dict[str, Any], location: LocationConfig) -> MeteoSnapshot:
    current_raw = raw["current"]
    current = CurrentConditions(
        temperature_c=current_raw["temperature_2m"],
        apparent_temperature_c=current_raw["apparent_temperature"],
        weather_code=current_raw["weather_code"],
    )

    daily = raw["daily"]
    hourly = raw["hourly"]

    hourly_by_date: dict[str, list[HourlyForecast]] = {}
    for time_str, temperature, apparent, precip_prob, precip, code in zip(
        hourly["time"],
        hourly["temperature_2m"],
        hourly["apparent_temperature"],
        hourly["precipitation_probability"],
        hourly["precipitation"],
        hourly["weather_code"],
        strict=True,
    ):
        day_key = time_str[:10]
        hourly_by_date.setdefault(day_key, []).append(
            HourlyForecast(
                time=datetime.fromisoformat(time_str),
                temperature_c=temperature,
                apparent_temperature_c=apparent,
                precipitation_probability_pct=precip_prob,
                precipitation_mm=precip,
                weather_code=code,
            )
        )

    days: list[DailyForecast] = []
    for (
        day_key,
        temperature_max,
        temperature_min,
        apparent_max,
        apparent_min,
        precipitation_sum,
        precipitation_probability_max,
        code,
    ) in zip(
        daily["time"],
        daily["temperature_2m_max"],
        daily["temperature_2m_min"],
        daily["apparent_temperature_max"],
        daily["apparent_temperature_min"],
        daily["precipitation_sum"],
        daily["precipitation_probability_max"],
        daily["weather_code"],
        strict=True,
    ):
        days.append(
            DailyForecast(
                date=date_type.fromisoformat(day_key),
                temperature_min_c=temperature_min,
                temperature_max_c=temperature_max,
                apparent_temperature_min_c=apparent_min,
                apparent_temperature_max_c=apparent_max,
                precipitation_total_mm=precipitation_sum,
                precipitation_probability_max_pct=precipitation_probability_max,
                weather_code=code,
                hourly=hourly_by_date.get(day_key, []),
            )
        )

    return MeteoSnapshot(location=location, current=current, days=days)
