from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.agents.core.errors import RetryableFetchError
from app.agents.meteo import client
from app.agents.meteo.location import DEFAULT_LOCATION
from tests.utils.open_meteo import RAW_FORECAST


def test_fetch_forecast_succeeds() -> None:
    with patch.object(client, "_request", return_value=RAW_FORECAST) as request:
        forecast = client.fetch_forecast(DEFAULT_LOCATION)

    assert forecast == RAW_FORECAST
    assert request.call_count == 1


def test_fetch_forecast_raises_retryable_on_a_429_without_retry_after() -> None:
    response = httpx.Response(429, headers={}, request=httpx.Request("GET", "x"))
    error = httpx.HTTPStatusError(
        "rate limited", request=response.request, response=response
    )
    with patch.object(client, "_request", side_effect=error):
        with pytest.raises(RetryableFetchError) as exc_info:
            client.fetch_forecast(DEFAULT_LOCATION)

    assert exc_info.value.retry_after_seconds is None


def test_fetch_forecast_respects_a_retry_after_header() -> None:
    response = httpx.Response(
        429, headers={"Retry-After": "120"}, request=httpx.Request("GET", "x")
    )
    error = httpx.HTTPStatusError(
        "rate limited", request=response.request, response=response
    )
    with patch.object(client, "_request", side_effect=error):
        with pytest.raises(RetryableFetchError) as exc_info:
            client.fetch_forecast(DEFAULT_LOCATION)

    assert exc_info.value.retry_after_seconds == 120.0


def test_fetch_forecast_raises_retryable_on_a_network_error() -> None:
    with patch.object(
        client, "_request", side_effect=httpx.ConnectError("boom", request=MagicMock())
    ):
        with pytest.raises(RetryableFetchError) as exc_info:
            client.fetch_forecast(DEFAULT_LOCATION)

    assert exc_info.value.retry_after_seconds is None
