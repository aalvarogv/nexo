# ADR 0013 — External watchdog: a GitHub Actions health check, not an agent

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

Centinela (`docs/agents/centinela.md`) watches every other *agent* — but it runs inside the backend. If the backend process itself is down (a bad deploy, Render's free tier failing to wake, a crash), Centinela can't run either, and nothing inside Nexo is in a position to notice, let alone report it. `.claude/progress.md`'s Block 6 scope names this gap directly: an hourly check that lives outside the backend and notifies independently of it.

## Decision

**A GitHub Actions workflow, not an agent.** `.github/workflows/external-watchdog.yml` runs hourly (`workflow_dispatch` too, for a manual check) and calls the existing, unauthenticated `GET /api/v1/utils/health-check/` endpoint. No proposed action, no autonomy level, no run logged anywhere in Nexo's own data — it's deterministic and scheduled with no judgement involved, which `docs/agents/architecture.md` §2 already defines as an automation, not an agent, and keeps it out of the agent catalogue.

**Telegram, sent directly from the workflow, not through the backend.** The whole point is reporting a backend that may not be reachable, so the notification can't go through `app.agents.core.telegram.send_telegram_message` — that only runs inside the backend. The workflow calls `POST https://api.telegram.org/bot<token>/sendMessage` itself via `curl`, exactly the same request shape as that function (ADR 0005), just issued from GitHub's runner instead. This means `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` need to exist as **GitHub repository secrets** too, not only as the backend's own (Render) environment variables — the same two-places-for-one-credential pattern `AGENT_SCHEDULER_TOKEN` already uses (ADR 0003). If either is unset, the step logs that Telegram isn't configured and exits cleanly rather than failing the run over a missing *optional* credential.

**One retry, generous timeout, to absorb a cold start — not to mask a real outage.** Render's free tier sleeps after inactivity; `trigger-due.yml` already wakes it hourly at a different offset (`:07` vs. this workflow's `:23`), but the two can't be assumed to run in a useful order relative to each other. `curl --retry 1 --retry-delay 15 --max-time 60` gives one slow wake-up a fair chance before calling it down, without retrying indefinitely.

**The run fails too, not just the Telegram message.** After notifying, a final step re-raises the failure so the workflow run itself shows red in the Actions tab — a second, free signal (GitHub's own run-failure notifications, if the owner has those on) alongside Telegram, at no extra cost.

## Consequences

- **Positive:** the one failure mode Centinela structurally can't cover (the backend being down) is now covered, with no new infrastructure and no cost.
- **Positive:** reuses the existing health endpoint and the existing Telegram bot — no new backend code, no new table, no new UI.
- **Negative:** no deduplication. If the backend stays down for several hours, the owner gets one Telegram message every hour, not just once at the start of the outage — accepted for now rather than building stateful dedup (there's nowhere to durably store "already notified" outside the backend this check exists to cover for). Revisit only if this turns out to actually be annoying in practice.
- **Known gap:** like `trigger-due.yml`, this depends on GitHub Actions' own scheduler, which doesn't guarantee exact timing — an acceptable approximation for an hourly check, not a real-time alert.
