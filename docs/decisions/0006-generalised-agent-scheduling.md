# ADR 0006 — Generalised agent scheduling: one hourly trigger for every agent

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

ADR 0003 gave Meteo a production scheduling mechanism: a GitHub Actions workflow on a daily cron calls a protected per-agent endpoint (`POST /agents/{slug}/trigger-scheduled`), which checks whether that one agent is actually due and runs it if so. Centinela (Block 3) reused the same shape with its own workflow (`trigger-centinela.yml`) and its own daily time.

Block 5 adds **Baymax**, a third scheduled agent, and Block 7 (`feat/weekly-review`) will add **Lisa** on a *weekly* schedule (Sundays 20:00). One workflow file and one cron entry per agent was already duplication at two agents; at three (soon four, with Casio and Pat in Block 8 also syncing daily) it stops being "a small amount of copy-paste" and becomes a maintenance tax — every new scheduled agent means a new workflow file, a new GitHub secret reference, and a new cron line to keep in sync with `Agent.schedule` in the database.

## Decision

### One endpoint, one workflow

- **`POST /api/v1/agents/trigger-due`** replaces every per-agent `trigger-scheduled` endpoint. It loads every agent with a `schedule` configured and calls the same `trigger_scheduled_run` (`app.agents.core.scheduler`) for each — unchanged, just called in a loop instead of once. Each agent's outcome (`ran` / `skipped` / `error`) is reported separately in the response; one agent being not due, paused or already running never affects the others.
- Only the **scheduled**-trigger path is consolidated. The per-agent `trigger-scheduled` endpoint is removed outright, with nothing per-agent left in its place — but manual and event triggers never went through it to begin with, so they are unaffected: `POST /agents/{id}/run` ("Run now") and the stale-while-revalidate refresh behind each agent's own read endpoint (e.g. `GET /agents/meteo/forecast`, architecture.md §3) still call `app.agents.core.runner` directly, same as before this ADR.
- **One GitHub Actions workflow, `trigger-due.yml`**, on a single hourly cron (`7 * * * *`, `Europe/Madrid` — keeping the ADR 0003 convention of landing a few minutes off the top-of-the-hour load spike). `trigger-meteo.yml` and `trigger-centinela.yml` are deleted outright, not just disabled: GitHub Actions only schedules workflows that exist on the default branch, so merging their removal *is* the retirement — no extra production step needed.
- Hourly, not per-agent-exact-time, because the endpoint already re-derives "is it actually due" itself (see below) — the workflow's only job is to call it often enough that no agent's window is missed by more than an hour, which is a looser requirement than ADR 0003's original "once daily, close to 09:00" framing assumed when it was written for a single agent.

### Weekly schedules

Lisa (Block 7) needs "Sundays 20:00", not "every day at some time". Rather than a schema change, `Agent.schedule` gains one **optional** key:

- `day_of_week`: one of `mon|tue|wed|thu|fri|sat|sun`, omitted entirely for a daily schedule.

`is_due` (`app.agents.core.scheduler`) gates on it before the existing time check: if the key is absent, behaviour is identical to before (this is additive, not a breaking change — Meteo's and Centinela's `schedule` rows need no data migration). If present, the local day of week must match too. `next_scheduled_at` walks forward day by day until it finds a matching weekday, for display in the Agents UI. The local in-process dev scheduler (`app.main.lifespan`) passes `day_of_week` straight through to APScheduler's `CronTrigger`, which accepts the same three-letter codes natively.

The `daily_at` key name is kept as-is for a weekly schedule too (it means "local time of day", not literally "every day") rather than renaming it — renaming would touch every seeded agent row with no functional benefit, for a field whose meaning is already documented here and at the call site.

### What stays from ADR 0003

- The "is it actually due" re-check, the atomic running-claim, the per-agent cooldown and the orphaned-run reclaim (architecture.md §4, §6) are all unchanged — `trigger-due` is a thin loop around the exact same `trigger_scheduled_run` the old per-agent endpoint called.
- The local-dev in-process scheduler still runs one APScheduler cron job per agent (reading the schedule once at startup) — that part was never duplicated per agent in the first place, so there was nothing to generalise there.

## Consequences

- **Positive:** adding a new scheduled agent (Baymax now; Lisa, Casio, Pat later) needs zero new workflow files, zero new cron entries and zero new GitHub secrets wiring — just a `schedule` value in its seed row. One fewer moving part to keep in sync as the platform grows.
- **Negative:** a single slow or failing agent inside the loop could in theory delay the ones after it in the same request; acceptable for a handful of lightweight, deterministic agents sharing one request with a short per-agent timeout, revisit only if that stops being true.
- **Known gap carried over from ADR 0003:** GitHub still auto-disables scheduled workflows on a public repository after 60 days of inactivity — one workflow to re-enable instead of several is a (minor) improvement, not a fix.
