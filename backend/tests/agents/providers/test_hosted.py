from unittest.mock import patch

import httpx
import pytest
from pydantic import BaseModel

from app.agents.providers.hosted import GeminiProvider
from app.core.config import settings


class _Diagnosis(BaseModel):
    action: str
    confidence: float


@pytest.fixture
def configured_gemini():
    original = settings.GEMINI_API_KEY
    settings.GEMINI_API_KEY = "test-key"
    yield
    settings.GEMINI_API_KEY = original


def _gemini_response(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
        },
        request=httpx.Request("POST", "https://example.com"),
    )


def test_complete_is_a_no_op_without_an_api_key() -> None:
    settings.GEMINI_API_KEY = None
    with patch("httpx.post") as mock_post:
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None
    mock_post.assert_not_called()


@pytest.mark.usefixtures("configured_gemini")
def test_complete_returns_validated_structured_output() -> None:
    body = '{"action": "re_enable", "confidence": 0.9}'
    with patch("httpx.post", return_value=_gemini_response(body)):
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)

    assert result is not None
    assert result.data == _Diagnosis(action="re_enable", confidence=0.9)
    assert result.model == "gemini-2.5-flash"
    assert result.input_tokens == 10
    assert result.output_tokens == 5


@pytest.mark.usefixtures("configured_gemini")
def test_complete_returns_none_on_http_error() -> None:
    with patch("httpx.post", side_effect=httpx.ConnectError("boom")):
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None


@pytest.mark.usefixtures("configured_gemini")
def test_complete_returns_none_when_the_response_does_not_match_the_schema() -> None:
    with patch("httpx.post", return_value=_gemini_response('{"not": "matching"}')):
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None


@pytest.mark.usefixtures("configured_gemini")
def test_complete_returns_none_on_non_json_response_body() -> None:
    """A 200 with a body that isn't JSON at all (truncated response, an
    HTML error page from a proxy in front of Gemini...) must degrade to
    "no result" like any other malformed response, not raise."""
    non_json_response = httpx.Response(
        200,
        content=b"<html>not json</html>",
        request=httpx.Request("POST", "https://example.com"),
    )
    with patch("httpx.post", return_value=non_json_response):
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None


@pytest.mark.usefixtures("configured_gemini")
def test_complete_returns_none_on_malformed_response_body() -> None:
    bad_response = httpx.Response(
        200,
        json={"unexpected": "shape"},
        request=httpx.Request("POST", "https://example.com"),
    )
    with patch("httpx.post", return_value=bad_response):
        result = GeminiProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None
