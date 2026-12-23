# ADR 0011 — The local worker: a standalone script, not a backend process

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Private-sensitivity data (mail, health data, the CV — architecture.md §5) must only ever reach a local model (Ollama), never a hosted provider (ADR 0010). The backend runs on Render; the owner's own Ollama install runs on his own PC. Neither can reach the other directly — Render can't open a connection into a home network, and there's no public inbound port to Ollama worth opening (that would mean exposing a local model server to the internet, a materially different risk than this project's zero-cost/no-exposure posture accepts). So a private call can't be synchronous: this ADR is about what runs where to make it work anyway.

## Decision

**A job queue, not a direct call.** `app.agents.core.llm.request_completion(..., sensitivity="private")` writes an `LlmJob` row (`id, agent_id, run_id, prompt, response_schema, status, result, error, created_at, claimed_at, completed_at`) and returns `None` immediately. No agent run in Block 6 blocks waiting for a private completion — the result, if any, lands as a row a later run (or a future UI) can read. This is a real limitation (an agent can't get a same-run answer to "what does this private email say"), accepted because nothing in this block actually needs that yet; Pat (Block 7) is the first agent that will, and by then this queue already exists to build on.

**The worker is a standalone script, not part of the backend.** `worker/ollama_worker.py` lives at the repo root, outside `backend/` and its uv workspace, because it runs on a different machine under a different trust boundary — the owner's own PC, started by hand (or a future `systemd`/launchd job, not built here), never inside Docker or deployed to Render. It uses `uv run worker/ollama_worker.py` with inline PEP 723 script metadata (`# /// script ... dependencies = ["httpx"] ///`) rather than a `backend/pyproject.toml` entry: `uv run` installs that single dependency into a throwaway environment on first run, so the script needs nothing from the backend's own virtualenv and doesn't touch the shared `pyproject.toml`/`uv.lock`, which the project only changes deliberately.

**Polling, bearer token, same shape as the scheduler.** The worker calls `POST /agents/llm-jobs/claim` (header `X-Worker-Token`) on a fixed interval (`WORKER_POLL_INTERVAL_SECONDS`, default 15s) — the same "a machine polls a protected endpoint" shape as the GitHub Actions scheduler (`AGENT_SCHEDULER_TOKEN`, `X-Scheduler-Token`, ADR 0006), but its own separate token: a different machine, a credential the owner can rotate independently of the scheduler's. Claiming is the same conditional-`UPDATE`-wins pattern as `runner._claim_agent` (architecture.md §4, "Atomic start") — there's only ever one worker process in practice, but nothing stops a second one from existing, so the claim is still race-safe. On completion it calls `POST /agents/llm-jobs/{id}/complete` with the raw result (or an error string); the backend's own validation there is intentionally shallow — it just records what the worker sent. **Strict validation against the Pydantic model the caller originally asked for happens back in that caller's own code**, the next time it reads the job (it has the real class in-process again by then; the backend in between never does, since a `response_schema` crossing the HTTP boundary to the worker is a plain JSON Schema dict, not a live Python class). This mirrors ADR 0010's "never trust a provider's output, always re-validate against the real model" rule — it's just that here the re-validation happens one hop later than for the synchronous hosted path.

**No systemd unit, no auto-start, no retry-on-failure supervision.** Out of scope for Block 6: nothing yet produces enough private-sensitivity calls to need the worker running unattended and self-healing. Running it by hand in a terminal when needed is enough until Pat (Block 7) gives it a real, regular job.

## Consequences

- **Positive:** the backend's deployment (Render, Docker) is completely unaffected by this — no new service to deploy, no new port, no change to `compose.yml`.
- **Positive:** the worker script has exactly one dependency (`httpx`) and no import from `app`, so it keeps working even if the backend's own dependencies change shape.
- **Negative:** a private LLM call is fire-and-forget from the agent's point of view in this block — there's no "wait up to N seconds" option yet for an agent that genuinely can't proceed without the answer in the same run. Will need revisiting once a real agent needs that (most likely Pat).
- **Known gap:** the worker only runs when the owner remembers to start it. Fine while nothing depends on it; Block 7 should reconsider (e.g. a login-item/launchd job) once Pat gives it a reason to run continuously.
