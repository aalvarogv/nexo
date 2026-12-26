from typing import Any

# A recorded, trimmed MET Norway Locationforecast 2.0 "complete" response
# (ADR 0019) used by Meteo provider tests instead of live calls. The last
# day deliberately has no `next_1_hours` block on either entry, to
# exercise the daily-only (6-hourly) fallback path in
# `app.agents.meteo.providers.normalise_met_norway_forecast`.
RAW_MET_NORWAY_FORECAST: dict[str, Any] = {
    "type": "Feature",
    "properties": {
        "timeseries": [
            {
                "time": "2026-12-04T00:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 4.0}},
                    "next_1_hours": {
                        "summary": {"symbol_code": "cloudy"},
                        "details": {
                            "precipitation_amount": 0.0,
                            "probability_of_precipitation": 5.0,
                        },
                    },
                },
            },
            {
                "time": "2026-12-04T12:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 12.0}},
                    "next_1_hours": {
                        "summary": {"symbol_code": "clearsky_day"},
                        "details": {
                            "precipitation_amount": 0.0,
                            "probability_of_precipitation": 10.0,
                        },
                    },
                },
            },
            {
                "time": "2026-12-05T00:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 5.5}},
                    "next_1_hours": {
                        "summary": {"symbol_code": "rain"},
                        "details": {
                            "precipitation_amount": 1.0,
                            "probability_of_precipitation": 50.0,
                        },
                    },
                },
            },
            {
                "time": "2026-12-05T12:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 13.5}},
                    "next_1_hours": {
                        "summary": {"symbol_code": "rain"},
                        "details": {
                            "precipitation_amount": 2.4,
                            "probability_of_precipitation": 60.0,
                        },
                    },
                },
            },
            {
                "time": "2026-12-06T00:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 3.0}},
                    "next_6_hours": {
                        "summary": {"symbol_code": "fair_day"},
                        "details": {
                            "precipitation_amount": 0.0,
                            "probability_of_precipitation": 5.0,
                        },
                    },
                },
            },
            {
                "time": "2026-12-06T12:00:00Z",
                "data": {
                    "instant": {"details": {"air_temperature": 11.0}},
                    "next_6_hours": {
                        "summary": {"symbol_code": "fair_day"},
                        "details": {
                            "precipitation_amount": 0.0,
                            "probability_of_precipitation": 5.0,
                        },
                    },
                },
            },
        ]
    },
}
