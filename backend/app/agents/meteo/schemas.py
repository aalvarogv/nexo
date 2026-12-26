from datetime import date, datetime
from typing import Literal

from sqlmodel import SQLModel

# "open-meteo" is the default and the only provider tried on anything
# other than a 429 (ADR 0019); "met-norway" means this snapshot came
# from the fallback, which needs its own attribution wherever it's shown
# ("Based on data from MET Norway", NLOD 2.0 / CC BY 4.0).
ForecastProvider = Literal["open-meteo", "met-norway"]


class LocationConfig(SQLModel):
    name: str
    country: str
    latitude: float
    longitude: float
    timezone: str


class CurrentConditions(SQLModel):
    temperature_c: float
    apparent_temperature_c: float
    weather_code: int


class HourlyForecast(SQLModel):
    time: datetime
    temperature_c: float
    apparent_temperature_c: float
    precipitation_probability_pct: float
    precipitation_mm: float
    weather_code: int


class DailyForecast(SQLModel):
    date: date
    temperature_min_c: float
    temperature_max_c: float
    apparent_temperature_min_c: float
    apparent_temperature_max_c: float
    precipitation_total_mm: float
    precipitation_probability_max_pct: float
    weather_code: int
    hourly: list[HourlyForecast]


class MeteoSnapshot(SQLModel):
    location: LocationConfig
    current: CurrentConditions
    # Today, tomorrow and the day after, in that order.
    days: list[DailyForecast]
    provider: ForecastProvider = "open-meteo"


class MeteoForecastPublic(MeteoSnapshot):
    # When the run that produced this snapshot finished, so the UI can show
    # "Updated X ago" without needing a second request.
    finished_at: datetime
    # Computed server-side (see app.agents.core.staleness) so the frontend
    # never has to compare its own clock against `finished_at`.
    is_stale: bool
    is_running: bool
