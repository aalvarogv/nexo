from datetime import date, datetime

from sqlmodel import SQLModel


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
