from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.agents.core.errors import RetryableFetchError
from app.agents.meteo import client
from app.agents.meteo.location import DEFAULT_LOCATION
from tests.utils.met_norway import RAW_MET_NORWAY_FORECAST
from tests.utils.open_meteo import RAW_FORECAST


def _rate_limited() -> httpx.HTTPStatusError:
    response = httpx.Response(429, headers={}, request=httpx.Request("GET", "x"))
    return httpx.HTTPStatusError(
        "rate limited", request=response.request, response=response
    )


def test_fetch_forecast_succeeds() -> None:
    with patch.object(client, "_request", return_value=RAW_FORECAST) as request:
        result = client.fetch_forecast(DEFAULT_LOCATION)

    assert result == client.FetchResult(raw=RAW_FORECAST, provider="open-meteo")
    assert request.call_count == 1


def test_fetch_forecast_raises_retryable_on_a_429_without_retry_after() -> None:
    with (
        patch.object(client, "_request", side_effect=_rate_limited()),
        patch.object(
            client, "fetch_met_norway_forecast", side_effect=RetryableFetchError("x")
        ),
    ):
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
    with (
        patch.object(client, "_request", side_effect=error),
        patch.object(
            client, "fetch_met_norway_forecast", side_effect=RetryableFetchError("x")
        ),
    ):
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


def test_a_429_falls_back_to_met_norway() -> None:
    with (
        patch.object(client, "_request", side_effect=_rate_limited()),
        patch.object(
            client,
            "fetch_met_norway_forecast",
            return_value=RAW_MET_NORWAY_FORECAST,
        ) as met_norway,
    ):
        result = client.fetch_forecast(DEFAULT_LOCATION)

    assert result == client.FetchResult(
        raw=RAW_MET_NORWAY_FORECAST, provider="met-norway"
    )
    assert met_norway.call_count == 1


def test_a_429_with_a_failing_fallback_still_raises_the_original_error() -> None:
    with (
        patch.object(client, "_request", side_effect=_rate_limited()),
        patch.object(
            client,
            "fetch_met_norway_forecast",
            side_effect=RetryableFetchError("MET Norway also down"),
        ),
    ):
        with pytest.raises(RetryableFetchError) as exc_info:
            client.fetch_forecast(DEFAULT_LOCATION)

    assert "Open-Meteo returned 429" in str(exc_info.value)


def test_a_non_429_status_never_tries_the_fallback() -> None:
    response = httpx.Response(500, headers={}, request=httpx.Request("GET", "x"))
    error = httpx.HTTPStatusError(
        "server error", request=response.request, response=response
    )
    with (
        patch.object(client, "_request", side_effect=error),
        patch.object(client, "fetch_met_norway_forecast") as met_norway,
    ):
        with pytest.raises(RetryableFetchError):
            client.fetch_forecast(DEFAULT_LOCATION)

    assert met_norway.call_count == 0
