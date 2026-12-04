from app.agents.meteo.location import DEFAULT_LOCATION
from app.agents.meteo.normalise import normalise_forecast
from tests.utils.open_meteo import RAW_FORECAST


def test_normalise_forecast_builds_three_days_with_hourly_detail() -> None:
    snapshot = normalise_forecast(RAW_FORECAST, DEFAULT_LOCATION)

    assert snapshot.location == DEFAULT_LOCATION
    assert snapshot.current.temperature_c == 8.4
    assert snapshot.current.apparent_temperature_c == 6.1
    assert snapshot.current.weather_code == 3

    assert [str(day.date) for day in snapshot.days] == [
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
    ]

    today = snapshot.days[0]
    assert today.temperature_min_c == 4.0
    assert today.temperature_max_c == 12.0
    assert today.precipitation_total_mm == 0.0
    assert today.precipitation_probability_max_pct == 10
    assert [hour.temperature_c for hour in today.hourly] == [4.0, 12.0]

    tomorrow = snapshot.days[1]
    assert tomorrow.precipitation_total_mm == 2.4
    assert [hour.precipitation_mm for hour in tomorrow.hourly] == [1.0, 2.4]
