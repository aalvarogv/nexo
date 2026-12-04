from typing import Any

# A recorded, trimmed Open-Meteo forecast response (3 days, 2 hourly
# points per day) used by Meteo agent tests instead of live calls.
RAW_FORECAST: dict[str, Any] = {
    "current": {
        "time": "2026-12-04T10:00",
        "temperature_2m": 8.4,
        "apparent_temperature": 6.1,
        "weather_code": 3,
    },
    "daily": {
        "time": ["2026-12-04", "2026-12-05", "2026-12-06"],
        "temperature_2m_max": [12.0, 13.5, 11.0],
        "temperature_2m_min": [4.0, 5.5, 3.0],
        "apparent_temperature_max": [10.0, 11.0, 9.0],
        "apparent_temperature_min": [2.0, 3.0, 1.0],
        "precipitation_sum": [0.0, 2.4, 0.0],
        "precipitation_probability_max": [10, 60, 5],
        "weather_code": [3, 61, 1],
    },
    "hourly": {
        "time": [
            "2026-12-04T00:00",
            "2026-12-04T12:00",
            "2026-12-05T00:00",
            "2026-12-05T12:00",
            "2026-12-06T00:00",
            "2026-12-06T12:00",
        ],
        "temperature_2m": [4.0, 12.0, 5.5, 13.5, 3.0, 11.0],
        "apparent_temperature": [2.0, 10.0, 3.0, 11.0, 1.0, 9.0],
        "precipitation_probability": [5, 10, 50, 60, 0, 5],
        "precipitation": [0.0, 0.0, 1.0, 2.4, 0.0, 0.0],
        "weather_code": [3, 3, 61, 61, 1, 1],
    },
}
