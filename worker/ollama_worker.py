# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
"""Polls Nexo for private-sensitivity LLM jobs and runs them against a
local Ollama install.

Deliberately not part of the `backend` package or its uv workspace: this
runs on the owner's own PC, never in Docker or on Render, and the
backend can't reach it (or vice versa) except over this HTTP poll. See
docs/decisions/0011-local-worker.md. Run with:

    NEXO_BACKEND_URL=https://... AGENT_WORKER_TOKEN=... uv run worker/ollama_worker.py

`uv run` reads the inline dependency block above and installs `httpx`
into a throwaway environment — no shared `pyproject.toml`/`uv.lock` entry
needed for a script that only ever runs on one machine.
"""

import json
import os
import sys
import time

import httpx

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
POLL_INTERVAL_SECONDS = int(os.environ.get("WORKER_POLL_INTERVAL_SECONDS", "15"))


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        print(f"missing required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


def claim_job(backend_url: str, headers: dict[str, str]) -> dict | None:
    response = httpx.post(
        f"{backend_url}/api/v1/agents/llm-jobs/claim", headers=headers, timeout=30
    )
    response.raise_for_status()
    return response.json()


def run_on_ollama(prompt: str, response_schema: dict) -> tuple[dict | None, str | None]:
    schema_prompt = (
        f"{prompt}\n\nRespond with a single JSON object matching this "
        f"schema, and nothing else:\n{response_schema}"
    )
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
    except httpx.HTTPError as error:
        return None, f"ollama request failed: {error}"
    raw = response.json().get("response", "")
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as error:
        return None, f"ollama response was not valid JSON: {error}"


def complete_job(
    backend_url: str,
    headers: dict[str, str],
    job_id: str,
    *,
    result: dict | None,
    error: str | None,
) -> bool:
    """Returns False if the backend no longer considers this job ours:
    its lease ran out (e.g. the machine slept mid-job) and it was put back
    in the queue or failed. That's expected, not a crash — the result is
    simply discarded and the job runs again from the queue."""
    response = httpx.post(
        f"{backend_url}/api/v1/agents/llm-jobs/{job_id}/complete",
        headers=headers,
        json={"result": result, "error": error},
        timeout=30,
    )
    if response.status_code == 409:
        return False
    response.raise_for_status()
    return True


def main() -> None:
    backend_url = _env("NEXO_BACKEND_URL").rstrip("/")
    worker_token = _env("AGENT_WORKER_TOKEN")
    headers = {"X-Worker-Token": worker_token}

    print(
        f"polling {backend_url} every {POLL_INTERVAL_SECONDS}s for private LLM jobs..."
    )
    while True:
        job = claim_job(backend_url, headers)
        if job is None:
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        print(f"claimed job {job['id']}")
        result, error = run_on_ollama(job["prompt"], job["response_schema"])
        if not complete_job(
            backend_url, headers, job["id"], result=result, error=error
        ):
            print(f"job {job['id']} was reclaimed (lease expired); result discarded")
            continue
        print(f"completed job {job['id']}" + (f" (failed: {error})" if error else ""))


if __name__ == "__main__":
    main()
