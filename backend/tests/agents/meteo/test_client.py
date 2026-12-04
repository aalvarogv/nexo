from unittest.mock import patch

import httpx
import pytest

from app.agents.meteo import client
from app.agents.meteo.location import DEFAULT_LOCATION
from tests.utils.open_meteo import RAW_FORECAST


def test_fetch_forecast_succeeds_on_first_attempt() -> None:
    with (
        patch.object(client, "_request", return_value=RAW_FORECAST) as request,
        patch("app.agents.meteo.client.time.sleep") as sleep,
    ):
        forecast = client.fetch_forecast(DEFAULT_LOCATION)

    assert forecast == RAW_FORECAST
    assert request.call_count == 1
    sleep.assert_not_called()


def test_fetch_forecast_retries_then_succeeds() -> None:
    with (
        patch.object(
            client,
            "_request",
            side_effect=[httpx.HTTPError("boom"), RAW_FORECAST],
        ) as request,
        patch("app.agents.meteo.client.time.sleep") as sleep,
    ):
        forecast = client.fetch_forecast(DEFAULT_LOCATION)

    assert forecast == RAW_FORECAST
    assert request.call_count == 2
    sleep.assert_called_once()


def test_fetch_forecast_raises_after_exhausting_retries() -> None:
    with (
        patch.object(
            client, "_request", side_effect=httpx.HTTPError("boom")
        ) as request,
        patch("app.agents.meteo.client.time.sleep"),
    ):
        with pytest.raises(httpx.HTTPError):
            client.fetch_forecast(DEFAULT_LOCATION)

    assert request.call_count == client.MAX_ATTEMPTS
