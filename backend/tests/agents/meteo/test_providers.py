from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.agents.core.errors import RetryableFetchError
from app.agents.meteo import providers
from app.agents.meteo.location import DEFAULT_LOCATION
from tests.utils.met_norway import RAW_MET_NORWAY_FORECAST


def test_fetch_met_norway_forecast_sends_the_required_user_agent() -> None:
    captured: dict[str, object] = {}

    class _Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return RAW_MET_NORWAY_FORECAST

    class _Client:
        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def get(self, _url: str, *, params: object, headers: dict[str, str]) -> object:
            captured.update(headers)
            return _Response()

    with patch("httpx.Client", return_value=_Client()):
        forecast = providers.fetch_met_norway_forecast(DEFAULT_LOCATION)

    assert forecast == RAW_MET_NORWAY_FORECAST
    assert captured["User-Agent"] == providers.USER_AGENT


def test_fetch_met_norway_forecast_raises_retryable_on_a_429() -> None:
    response = httpx.Response(429, headers={}, request=httpx.Request("GET", "x"))
    error = httpx.HTTPStatusError(
        "rate limited", request=response.request, response=response
    )
    with patch("httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = error
        with pytest.raises(RetryableFetchError, match="MET Norway returned 429"):
            providers.fetch_met_norway_forecast(DEFAULT_LOCATION)


def test_fetch_met_norway_forecast_raises_retryable_on_a_network_error() -> None:
    with patch("httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = (
            httpx.ConnectError("boom", request=MagicMock())
        )
        with pytest.raises(RetryableFetchError, match="MET Norway request failed"):
            providers.fetch_met_norway_forecast(DEFAULT_LOCATION)


def test_normalise_met_norway_forecast_builds_three_days() -> None:
    snapshot = providers.normalise_met_norway_forecast(
        RAW_MET_NORWAY_FORECAST, DEFAULT_LOCATION
    )

    assert snapshot.provider == "met-norway"
    assert snapshot.location == DEFAULT_LOCATION
    assert [str(day.date) for day in snapshot.days] == [
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
    ]

    assert snapshot.current.temperature_c == 4.0
    assert snapshot.current.apparent_temperature_c == 4.0
    assert snapshot.current.weather_code == 3  # "cloudy"

    today = snapshot.days[0]
    assert today.temperature_min_c == 4.0
    assert today.temperature_max_c == 12.0
    assert today.precipitation_probability_max_pct == 10.0
    assert [hour.temperature_c for hour in today.hourly] == [4.0, 12.0]

    tomorrow = snapshot.days[1]
    assert tomorrow.precipitation_total_mm == 3.4
    assert tomorrow.precipitation_probability_max_pct == 60.0


def test_normalise_met_norway_forecast_falls_back_to_six_hourly_when_no_hourly_block() -> (
    None
):
    """The last day in the fixture has only `next_6_hours` blocks — it
    must still contribute to the daily aggregate, just with no `hourly`
    entries of its own."""
    snapshot = providers.normalise_met_norway_forecast(
        RAW_MET_NORWAY_FORECAST, DEFAULT_LOCATION
    )

    last_day = snapshot.days[2]
    assert last_day.hourly == []
    assert last_day.temperature_min_c == 3.0
    assert last_day.temperature_max_c == 11.0
    assert last_day.weather_code == 1  # "fair"


@pytest.mark.parametrize(
    ("symbol_code", "expected_wmo"),
    [
        ("clearsky_day", 0),
        ("clearsky_night", 0),
        ("partlycloudy_polartwilight", 2),
        ("heavyrainshowersandthunder", 97),
        ("made_up_symbol", 3),  # unmapped — safe default
    ],
)
def test_weather_code_maps_known_symbols_and_falls_back_for_unknown_ones(
    symbol_code: str, expected_wmo: int
) -> None:
    assert providers._weather_code(symbol_code) == expected_wmo
