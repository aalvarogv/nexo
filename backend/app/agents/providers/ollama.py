"""The private-sensitivity provider — never called by the backend.

The backend (Render) can't reach the owner's own machine, so nothing
here runs in-process: this class exists for the shape/contract (same
`LLMProvider` protocol as `hosted.GeminiProvider`, so both read the same
way) and for tests that exercise the local-worker path without a real
Ollama install. The real calls happen in `worker/ollama_worker.py`, a
standalone script run on the owner's own PC — deliberately not importing
this module, so it has no dependency on the backend's own environment.
See docs/decisions/0011-local-worker.md.
"""

import time

import httpx
from pydantic import ValidationError

from app.agents.providers.base import ResponseModelT, StructuredResult

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"


class OllamaProvider:
    name = "ollama"

    def complete(
        self, prompt: str, *, response_model: type[ResponseModelT]
    ) -> StructuredResult[ResponseModelT] | None:
        schema_prompt = (
            f"{prompt}\n\nRespond with a single JSON object matching this "
            f"schema, and nothing else:\n{response_model.model_json_schema()}"
        )
        started_at = time.monotonic()
        try:
            response = httpx.post(
                OLLAMA_URL,
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": schema_prompt,
                    "format": "json",
                    "stream": False,
                },
                timeout=120,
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
            data = response_model.model_validate_json(body["response"])
        except KeyError, ValidationError:
            return None
        return StructuredResult(
            data=data,
            model=OLLAMA_MODEL,
            input_tokens=body.get("prompt_eval_count", 0),
            output_tokens=body.get("eval_count", 0),
            latency_ms=latency_ms,
        )
