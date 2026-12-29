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
`OLLAMA_TIMEOUT_SECONDS` (default 120 — on a CPU-only machine, where a
single inference can take minutes, set this to 300 or higher). The
timeout must stay below the backend's claim lease, or every slow job
would be reclaimed mid-run; the worker checks that at startup and exits
otherwise.

A flaky connection to the backend (dropped Wi-Fi, or Render's free tier
waking from its own cold start, which can take upwards of 30s) never
crashes the worker: it backs off (`backoff_seconds`, 5s doubling up to a
5-minute cap) and keeps polling. `OLLAMA_KEEP_ALIVE` (default "30m") is
passed to every Ollama call so the model stays loaded between jobs
instead of reloading from disk each time; the worker also warms it up
once at startup (an empty-prompt request, Ollama's own idiom) so the
first real job doesn't pay that load time against its own timeout.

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
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_KEEP_ALIVE = os.environ.get("OLLAMA_KEEP_ALIVE", "30m")
POLL_INTERVAL_SECONDS = int(os.environ.get("WORKER_POLL_INTERVAL_SECONDS", "15"))
OLLAMA_TIMEOUT_SECONDS = float(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120"))
BACKOFF_BASE_SECONDS = 5
BACKOFF_MAX_SECONDS = 300
STARTUP_RETRY_ATTEMPTS = 6  # ~5 minutes of backoff — covers a cold start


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


def backoff_seconds(attempt: int) -> float:
    """5s, 10s, 20s, ... capped at `BACKOFF_MAX_SECONDS` — `attempt` is
    1-based (the first retry)."""
    return float(min(BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)), BACKOFF_MAX_SECONDS))


def fetch_lease_seconds(backend_url: str, headers: dict[str, str]) -> int:
    """Retries on a connection error (e.g. Render waking from its own
    cold start) rather than failing the whole worker before it even
    starts polling; gives up after `STARTUP_RETRY_ATTEMPTS` in case the
    URL or token is simply wrong."""
    attempt = 0
    while True:
        try:
            response = httpx.get(
                f"{backend_url}/api/v1/agents/llm-jobs/settings",
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()
            return int(response.json()["lease_seconds"])
        except httpx.HTTPError as error:
            attempt += 1
            if attempt > STARTUP_RETRY_ATTEMPTS:
                raise
            delay = backoff_seconds(attempt)
            print(
                f"backend unreachable ({type(error).__name__}); retrying in "
                f"{delay:g}s — likely a Render cold start",
                file=sys.stderr,
            )
            time.sleep(delay)


def claim_job(backend_url: str, headers: dict[str, str]) -> dict | None:
    response = httpx.post(
        f"{backend_url}/api/v1/agents/llm-jobs/claim", headers=headers, timeout=30
    )
    response.raise_for_status()
    return response.json()


def warm_up_ollama() -> None:
    """Pre-loads the model into memory before the first real job arrives,
    with an empty-prompt request (Ollama's own idiom) and the same
    `keep_alive` every real call uses. On a CPU-only machine the model's
    first load can take long enough to blow a job's own timeout
    otherwise. Best-effort: a failure here never stops the worker from
    starting — it just means the first real job pays the cold-load cost
    instead."""
    try:
        httpx.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": "",
                "keep_alive": OLLAMA_KEEP_ALIVE,
            },
            timeout=OLLAMA_TIMEOUT_SECONDS,
        )
        print(f"warmed up {OLLAMA_MODEL} (keep_alive={OLLAMA_KEEP_ALIVE})")
    except httpx.HTTPError as error:
        print(
            f"could not warm up {OLLAMA_MODEL} ({type(error).__name__}); it "
            "will load on first use instead",
            file=sys.stderr,
        )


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
                "keep_alive": OLLAMA_KEEP_ALIVE,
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

    warm_up_ollama()

    print(
        f"polling {backend_url} every {POLL_INTERVAL_SECONDS}s for private LLM jobs..."
    )
    failures = 0
    while True:
        try:
            job = claim_job(backend_url, headers)
        except httpx.HTTPError as error:
            failures += 1
            delay = backoff_seconds(failures)
            print(
                f"claim failed ({type(error).__name__}); retrying in {delay:g}s",
                file=sys.stderr,
            )
            time.sleep(delay)
            continue
        failures = 0
        if job is None:
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        print(f"claimed job {job['id']}")
        result, error = run_on_ollama(job["prompt"], job["response_schema"])
        try:
            completed = complete_job(
                backend_url, headers, job["id"], result=result, error=error
            )
        except httpx.HTTPError as http_error:
            print(
                f"complete failed ({type(http_error).__name__}); job will be "
                "reclaimed once its lease expires",
                file=sys.stderr,
            )
            continue
        if not completed:
            print(f"job {job['id']} was reclaimed (lease expired); result discarded")
            continue
        print(f"completed job {job['id']}" + (f" (failed: {error})" if error else ""))


if __name__ == "__main__":
    main()
