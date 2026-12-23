from unittest.mock import patch

import httpx
from pydantic import BaseModel

from app.agents.providers.ollama import OllamaProvider


class _Diagnosis(BaseModel):
    action: str
    confidence: float


def _ollama_response(text: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"response": text, "prompt_eval_count": 20, "eval_count": 8},
        request=httpx.Request("POST", "http://localhost:11434/api/generate"),
    )


def test_complete_returns_validated_structured_output() -> None:
    body = '{"action": "pause", "confidence": 0.5}'
    with patch("httpx.post", return_value=_ollama_response(body)):
        result = OllamaProvider().complete("diagnose this", response_model=_Diagnosis)

    assert result is not None
    assert result.data == _Diagnosis(action="pause", confidence=0.5)
    assert result.input_tokens == 20
    assert result.output_tokens == 8


def test_complete_returns_none_on_http_error() -> None:
    with patch("httpx.post", side_effect=httpx.ConnectError("boom")):
        result = OllamaProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None


def test_complete_returns_none_when_the_response_does_not_match_the_schema() -> None:
    with patch("httpx.post", return_value=_ollama_response("not json at all")):
        result = OllamaProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None


def test_complete_returns_none_on_non_json_response_body() -> None:
    """A 200 whose body isn't JSON at all must degrade to "no result",
    not raise an uncaught JSONDecodeError."""
    non_json_response = httpx.Response(
        200,
        content=b"not json",
        request=httpx.Request("POST", "http://localhost:11434/api/generate"),
    )
    with patch("httpx.post", return_value=non_json_response):
        result = OllamaProvider().complete("diagnose this", response_model=_Diagnosis)
    assert result is None
