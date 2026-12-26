# ADR 0019 — A fallback weather provider for Meteo, behind the same interface

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

Meteo's own diagnosis (see docs/agents/meteo.md "Limits and failure handling"): on a day it hit Open-Meteo's rate limit, it had made only about six requests — two scheduled runs, a few stale-while-revalidate refreshes, one failed event and one failed manual run — far below any documented Open-Meteo limit. The 429s are most likely caused by Render's free tier sharing an egress IP across unrelated projects, not by Nexo's own volume. That's now handled on the scheduling side: two fixed daily slots instead of hourly polling, SWR removed, and a single capped retry 45 minutes later (`app.agents.core.scheduler.is_due`, `retry_minutes`). But a shared IP can still be rate-limited for hours at a time, during which every Open-Meteo attempt — scheduled, retried or manual — fails the same way, and the owner sees a stale forecast for longer than necessary.

A free, no-card fallback provider, used only when Open-Meteo itself returns 429, would shorten that window without adding cost or giving up Open-Meteo as the default source.

## Decision

1. **Candidate: MET Norway's Locationforecast 2.0** (`api.met.no`), verified against its own documentation and terms (2026-12-25):
   - No API key, no cost, no card.
   - Requires a `User-Agent` identifying the app and a contact (e.g. `Nexo/1.0 github.com/aalvarogv/nexo`) — a generic or missing one (default `okhttp`/`Dalvik`/etc. user agents) gets a 403.
   - Rate limit: keep total traffic under 20 requests/second per application, and don't repeat an identical request more often than every 30 minutes (Nordic locations) or 3 hours (elsewhere) — honouring `Expires`/`If-Modified-Since` is expected. Far looser than what Meteo needs (two slots a day, one retry).
   - Data is under NLOD 2.0 / CC BY 4.0 — **attribution is required** ("Based on data from MET Norway", linking to the source) wherever its data is shown, separate from whatever Open-Meteo itself requires.
   - No restriction found on using it as a fallback behind another provider's interface, or on non-Nordic locations (coverage is global, Nordic locations just get a tighter repeat-request limit) — but the response shape is entirely different from Open-Meteo's (a timeseries of instant/period values per the Locationforecast schema, not Open-Meteo's `daily`/`hourly` arrays), so it needs its own normalisation into `MeteoSnapshot`, not a drop-in swap.
2. **Same interface, provider as an implementation detail.** `app.agents.meteo.client.fetch_forecast` still takes just a `LocationConfig`; which HTTP call it makes is chosen internally, never exposed to the API. It now returns a small `FetchResult(raw, provider)` rather than a bare dict — the two providers' raw shapes are different enough that `app.agents.meteo.agent` needs to know which normaliser to call (`normalise_forecast` or `providers.normalise_met_norway_forecast`), which is also exactly what lets it record `provider` in the run's own output. Open-Meteo stays the default and the only provider tried on anything other than a 429 (a timeout or connection error says nothing about whether the *other* provider is also down, and doubles the external calls for every ordinary blip).
3. **Only on a 429, and only once.** A 429 from Open-Meteo triggers one MET Norway attempt in the same run, in place of raising `RetryableFetchError` immediately. If MET Norway also fails, the run fails as today (`RetryableFetchError`, the schedule's own retry applies next). This caps worst-case external calls per run at two, not an alternating chain.
4. **Implemented.** `app.agents.meteo.providers` normalises MET Norway's Locationforecast response straight into `MeteoSnapshot`; `app.agents.meteo.client.fetch_forecast` tries it once on a 429 before raising `RetryableFetchError`, and `MeteoSnapshot.provider` records which one actually answered.

## Alternatives considered

- **wttr.in / other no-key weather APIs:** less clearly documented terms and reliability for an unattended daily job; MET Norway is a national meteorological service with a stable, versioned API and an explicit terms page.
- **A paid provider's free tier (OpenWeatherMap, Tomorrow.io, etc.):** ruled out by Nexo's zero-cost, no-card constraint — these require a card on file even on their free tier, or cap low enough to risk the same problem they're meant to solve.
- **Just widening Meteo's own retry window further:** doesn't help during a rate-limit episode that outlasts the window; a second provider is the only thing that actually shortens a true outage, as opposed to tuning around Nexo's own request volume (which the diagnosis above shows isn't the cause).

## Consequences

- **Positive:** a genuine Open-Meteo outage or rate-limit episode recovers within one run instead of waiting for the next scheduled slot; zero cost; no new secret (no API key to manage).
- **Negative:** a second response shape to normalise and keep in sync with `MeteoSnapshot`; a second attribution line to show wherever Meteo's data appears, whenever MET Norway's data was actually used; a second provider's own outages or rate limits to reason about, however unlikely both failing at once.
- **Follow-up:** none outstanding — built as described above, with recorded-response tests (no live calls) the same way Open-Meteo's are tested today, and the UI shows the required attribution only when the fallback was actually used.
