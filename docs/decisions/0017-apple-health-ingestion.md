# ADR 0017 — Apple Health ingestion: an iOS Shortcut pushes daily totals

- **Status:** Accepted
- **Date:** 2026-12-23

## Context

Baymax v2 (Block 12) needs real health data. Without some weeks of history it can't compute a baseline or a readiness signal, so storage should start well before Baymax logic does. Apple Health has no web API: the data lives on the iPhone, and only an app on the phone can read it. Building a native iOS app means a paid Apple developer account, which breaks the zero-cost constraint. Apple's own **Shortcuts** app can read Health samples and send an HTTP request, and it costs nothing.

## Decision

**Push from the phone, not pull.** A personal Shortcut automation on the owner's iPhone runs once a day. It sums or averages a few metrics for the day and sends them to `POST /api/v1/health/ingest`. The backend never reaches out. Setup steps: `docs/integrations/apple-health-shortcut.md`.

**A dedicated token, off by default.** The request carries `X-Health-Token`, compared in constant time with `HEALTH_INGEST_TOKEN`. This follows the same "unset means unusable" rule as the scheduler and worker tokens (ADR 0006, ADR 0011), so the endpoint refuses everything until the owner sets the token. When set, it must be at least 32 characters or the backend won't start, because the endpoint is internet-facing and has no lockout. It is separate from the other tokens because it lives on a phone, which is the device most likely to be lost, and it can only write health samples: it can't read them or call anything else. A user JWT doesn't work here (Shortcuts can't refresh one), and a health token doesn't work anywhere else.

**Daily totals, not raw samples.** Each row is one metric, day and value, for a fixed list of six metrics (steps, active energy, exercise minutes, sleep minutes, resting heart rate, HRV). Each metric has a plausible range, and the API rejects anything outside it with 422, along with unknown fields, future dates and anything older than 400 days. This keeps the stored data small and easy to read. It also matches what Baymax's readiness signal needs. Raw heart-rate series and per-workout data are out of scope.

**Idempotent by day.** `(metric, day, source)` is unique, and ingestion is a single `INSERT … ON CONFLICT DO UPDATE`. Sending a day again updates its value, even while an earlier request for the same day is still running, so a Shortcut that runs twice, or a backfill that overlaps, never duplicates a day. The limits are 500 samples per request and 5,000 per rolling 24 hours. They stop a leaked token from filling the free-tier database, and they sit far above the six samples a day the Shortcut sends.

**Storage only.** No agent reads `health_sample` in this change. The owner can check that the Shortcut works through the superuser-only `GET /api/v1/health/samples?days=14`. Baymax keeps its mocked Garmin provider (ADR 0007) until Block 12.

## Consequences

- **Positive:** costs nothing and needs no new dependency. The phone only sends a few numbers a day.
- **Positive:** the data can start building up now, independent of the agent blocks.
- **Negative:** Shortcuts may ask for confirmation before a personal automation runs, depending on the iOS version and the trigger. If it does, a day is missed unless the owner taps it. Re-sending is harmless, so a weekly backfill run covers the gaps.
- **Negative:** Render's free tier sleeps. The first request after a quiet period can take close to a minute, and a Shortcut may time out on it. The next run then sends the day again, which is idempotent.
- **Risk:** health data is private (architecture.md §5). It never appears in logs, notifications or step details. Sentry is configured to send no request bodies, and any future model use must go through the local worker only.
