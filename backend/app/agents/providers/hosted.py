"""The free hosted provider for public-sensitivity LLM calls.

Gemini's free API tier, chosen over the alternatives surveyed in
docs/decisions/0010-llm-provider-strategy.md: confirmed card-free, and
its "structured output" mode (`response_mime_type: application/json`)
still gets re-validated client-side against `response_model` rather than
trusted as-is — the free tier's own JSON mode is a prompting aid, not a
substitute for that validation.

A direct `httpx` call, not the `google-genai` SDK: one provider, one
endpoint, not worth a new dependency for.
"""

import time

import httpx
from pydantic import ValidationError

from app.agents.providers.base import ResponseModelT, StructuredResult
from app.core.config import settings

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


class GeminiProvider:
    name = "gemini"

    def complete(
        self, prompt: str, *, response_model: type[ResponseModelT]
    ) -> StructuredResult[ResponseModelT] | None:
        if not settings.GEMINI_API_KEY:
            return None
        schema_prompt = (
            f"{prompt}\n\nRespond with a single JSON object matching this "
            f"schema, and nothing else:\n{response_model.model_json_schema()}"
        )
        started_at = time.monotonic()
        try:
            response = httpx.post(
                GEMINI_URL,
                params={"key": settings.GEMINI_API_KEY},
                json={
                    "contents": [{"parts": [{"text": schema_prompt}]}],
                    "generationConfig": {"response_mime_type": "application/json"},
                },
                timeout=30,
            )
            response.raise_for_status()
        except httpx.HTTPError:
            return None
        latency_ms = int((time.monotonic() - started_at) * 1000)
        try:
            body = response.json()
        except ValueError:
            return None
        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            data = response_model.model_validate_json(text)
        except KeyError, IndexError, ValidationError:
            return None
        usage = body.get("usageMetadata", {})
        return StructuredResult(
            data=data,
            model=GEMINI_MODEL,
            input_tokens=usage.get("promptTokenCount", 0),
            output_tokens=usage.get("candidatesTokenCount", 0),
            latency_ms=latency_ms,
        )
