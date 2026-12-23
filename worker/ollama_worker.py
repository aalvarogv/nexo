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

Optional: `OLLAMA_MODEL`, `WORKER_POLL_INTERVAL_SECONDS`, and
`OLLAMA_TIMEOUT_SECONDS` (default 120 — raise it for CPU-only inference).
The timeout must stay below the backend's claim lease, or every slow job
would be reclaimed mid-run; the worker checks that at startup and exits
otherwise.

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
OLLAMA_TIMEOUT_SECONDS = float(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120"))


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        print(f"missing required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


class TimeoutExceedsLeaseError(Exception):
    pass


def check_timeout_fits_lease(timeout_seconds: float, lease_seconds: int) -> None:
    """A model call allowed to outlast the lease would have its job
    reclaimed (and run again) before it finished — refuse to start."""
    if timeout_seconds <= 0:
        raise TimeoutExceedsLeaseError("OLLAMA_TIMEOUT_SECONDS must be positive")
    if not lease_seconds > timeout_seconds:
        raise TimeoutExceedsLeaseError(
            f"OLLAMA_TIMEOUT_SECONDS ({timeout_seconds:g}s) must be below the "
            f"backend's claim lease ({lease_seconds}s): lower the timeout, or "
            "raise LLM_JOB_LEASE_MINUTES on the backend"
        )


def fetch_lease_seconds(backend_url: str, headers: dict[str, str]) -> int:
    response = httpx.get(
        f"{backend_url}/api/v1/agents/llm-jobs/settings", headers=headers, timeout=30
    )
    response.raise_for_status()
    return int(response.json()["lease_seconds"])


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
            timeout=OLLAMA_TIMEOUT_SECONDS,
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

    try:
        check_timeout_fits_lease(
            OLLAMA_TIMEOUT_SECONDS, fetch_lease_seconds(backend_url, headers)
        )
    except TimeoutExceedsLeaseError as error:
        print(f"refusing to start: {error}", file=sys.stderr)
        sys.exit(1)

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
