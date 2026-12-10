# ADR 0003 — Meteo scheduling: triggers, GitHub Actions cron and duplicate-run safety

- **Status:** Partially superseded by ADR 0006 — the per-agent GitHub Actions workflow and `trigger-scheduled` endpoint ("Production (Render)" below) are replaced by a single hourly `trigger-due` workflow/endpoint shared by every scheduled agent. The "is it actually due?" rule, duplicate/orphan-run safety, and the local in-process scheduler described below are unchanged and still apply.
- **Date:** 2026-12-04

## Context

The agents-platform core (data model, runner, Meteo agent, API — commit `f8a2930`) is in place; the next roadmap item is the scheduler (`docs/agents/architecture.md` §6, §11). The owner has decided when Meteo actually runs:

1. **Schedule:** once a day, at a configurable local time (default `09:00`, `Europe/Madrid`).
2. **Event:** a dashboard-driven background refresh when the cached snapshot is stale (default: older than 60 minutes) — stale-while-revalidate. *Reserved here; shipped with the WeatherCard migration (see Follow-up).*
3. **Manual:** the existing "Run now".

Turning this into a working scheduler runs into constraints that aren't obvious from the code:

- Render's free web service sleeps after inactivity — an in-process scheduler won't fire at 09:00 if nobody opened the app that morning.
- The deployed backend runs multiple worker processes (`fastapi run --workers 4`, see ADR 0001) — an in-process scheduler would register its cron job once per worker and run Meteo 4× every time.
- Every automatic trigger path (the production cron call, a future dashboard-driven refresh) needs the same protection against starting a run twice, and against a run left stuck after a process restart.
- Zero cost, no credit card.

## Decision

### Triggers

`AgentRun.trigger` keeps its three documented values (`schedule | event | manual`, already a free-form column — no schema change). `event` is reserved by this ADR but not implemented yet.

### Where the schedule runs

- **Local development:** an in-process scheduler (APScheduler, pinned to **3.11.3**, the latest 3.x stable — the 4.0 line is still pre-release), started from the FastAPI `lifespan` only when `ENABLE_AGENT_SCHEDULER=true` (set in the local `.env`; left unset in Render). It reads every agent's `schedule.daily_at` / `schedule.timezone` from the database **once, at startup**, and registers one timezone-aware cron job per agent. Changing an agent's schedule needs a restart to take effect — acceptable for single-developer local use, called out here so it isn't mistaken for a bug later. The test suite forces `ENABLE_AGENT_SCHEDULER` off in `conftest.py` regardless of the local `.env`, so running `pytest` never starts a real background scheduler (the `TestClient` fixture uses `with TestClient(app) as c:`, which does run the app's lifespan).
- **Production (Render):** no in-process scheduler at all — it would duplicate 4× (one per worker) and still miss a sleeping instance. Instead, a GitHub Actions workflow triggers a protected HTTP endpoint. GitHub Actions has supported an IANA `timezone` field on `schedule.cron` entries since March 2026, DST handled automatically, so this needs only **one** cron entry — no UTC/DST juggling in YAML:

  ```yaml
  on:
    schedule:
      - cron: "7 9 * * *"
        timezone: "Europe/Madrid"
    workflow_dispatch:
  ```

  `9:07` rather than `9:00` to land off the top-of-the-hour load spike many scheduled workflows hit. The workflow calls `POST /api/v1/agents/meteo/trigger-scheduled` with a static token in an `X-Scheduler-Token` header (`AGENT_SCHEDULER_TOKEN` — GitHub secret + Render env var, never logged). The call also wakes the sleeping backend, whether or not a run actually happens.

### Is it actually due?

GitHub Actions does **not** guarantee exact timing for scheduled workflows — a run can start late under load. A fixed tolerance window (e.g. "±10 minutes of 09:00") would risk missing the whole day if the trigger lands outside it. Instead, the triggered endpoint (and the local scheduler job, for consistency) asks one question:

> Is the current local time at or past `schedule.daily_at`, **and** is there no successful `schedule`-triggered run yet for today's local date?

If both hold, it runs; otherwise it's a no-op (`200 {"status": "skipped"}`, never a workflow failure). This makes an arbitrarily delayed trigger self-correcting — it simply runs as soon as it arrives — rather than causing a missed day.

### Duplicate and orphan safety (every trigger)

- **Atomic start:** claiming an agent to start a run is one conditional database update (`UPDATE agent SET status='running' WHERE id=... AND status != 'running'`), not a read-then-write. The deployed backend runs multiple worker processes, so this is what actually prevents two of them from starting the same agent's run at once — not the cooldown below, which is a softer business rule evaluated beforehand.
- **Cooldown:** an automatic trigger (`schedule` or `event`) is refused if the agent's last run finished less than a configurable cooldown ago (default 30 minutes). `manual` bypasses the cooldown — "Run now" should never silently no-op for the owner — but not the atomic running-claim above.
- **Orphaned runs:** a run stuck in `running` past a configurable timeout (default 15 minutes) is treated as orphaned — most likely a Render restart mid-run — marked failed, and its agent freed for the next run.

### Configuration

No migration needed; `Agent.schedule` and `Agent.config` are already JSON columns. New shape:

- `Agent.schedule`: `{"daily_at": "09:00", "timezone": "Europe/Madrid", "cooldown_minutes": 30}`
- `Agent.config` gains `"stale_after_minutes": 60`
- `Agent.limits` gains `"running_timeout_minutes": 15`

All of the scheduler's functions fall back to these same values in code when an agent row lacks the keys, so the `meteo` row already seeded in the live Render/Neon database (created today, before this decision) keeps working without a manual data fix.

## Consequences

- **Positive:** zero cost (GitHub Actions free tier, no new paid service); DST is handled by GitHub itself, no dual-cron UTC workaround; the trigger call doubles as the Render wake-up ping; safe under multiple worker processes; a late or delayed GitHub Actions run no longer risks losing a whole day.
- **Negative:** the local scheduler needs a restart to pick up a schedule change; GitHub's scheduled-workflow timing still isn't exact — mitigated by the is-it-due rule, not by precision.
- **Known gap:** GitHub auto-disables scheduled workflows on a **public repository** after 60 days with no repository activity. Not solved here — if the project goes quiet that long, the workflow needs a manual `gh workflow enable` (or a push) to resume. Worth a future staleness check in the System department (architecture.md §7) rather than a workaround now.
- **Follow-up:** the WeatherCard migration off the `/weather/` bridge (ADR 0002) is a separate task. It implements the `event` trigger for real: a user-facing refresh endpoint and freshness metadata on `/agents/meteo/forecast`.
