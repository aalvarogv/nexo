# ADR 0007 — Garmin integration: provider interface, mock for now

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

**Baymax** (Block 5, Health department) is meant to pull the owner's sleep, steps and workout data from Garmin Connect and use it to fill linked habits automatically (e.g. a "10,000 steps" habit marked done once Garmin reports enough steps that day). Per the session's cross-block rule, every external integration in Blocks 5–8 sits behind a provider interface with a mock default, and real providers are documented rather than built. This ADR covers why Garmin specifically stays mock-only for now, and what a real integration would need.

## Options for real Garmin data

1. **Garmin Connect Developer Program (official).** Garmin does offer API access for third-party apps, but it is a partner program: an application/approval process, aimed at companies and commercial integrations, not a published self-serve free tier for a single personal account. No confirmed zero-cost, no-credit-card path for a hobby project — fails this project's "zero cost, no card" constraint (CLAUDE.md §4) outright until (and unless) an application is actually submitted and approved.
2. **Unofficial libraries (e.g. `python-garminconnect` and similar).** These authenticate as the owner's own Garmin Connect web/app login and scrape the same endpoints the official apps use. Free and immediately usable, but:
   - **Account risk:** this isn't a published API — Garmin can change internal endpoints or auth flows without notice (breaking the integration until the library catches up) and, in principle, could flag or restrict accounts for automated access that falls outside normal app usage. The owner's personal Garmin account is the one at risk, not a disposable API key.
   - **Credential handling:** needs the owner's actual Garmin password (or a session token derived from it) stored somewhere the backend can reach — a materially different trust level than an API key scoped and revocable by a provider.
   - **Maintenance burden:** breakage follows Garmin's app changes, not a stable contract; fixes land in the community library on its own schedule, not Nexo's.
3. **Manual export / sync via a third-party bridge (e.g. Garmin's own data export, or a service like Gadgetbridge/Health Connect on the phone).** Possible, but turns a "daily automatic sync" agent into a manual or semi-manual step, defeating Baymax's actual purpose.

## Decision

Baymax talks to a `GarminProvider` interface (`app/agents/baymax/provider.py`, a `Protocol` with one method, `fetch_daily_summary(for_date) -> GarminDailySummary`), never to Garmin directly. The only implementation shipped in this block is `MockGarminProvider`: deterministic fake data derived from a hash of the date (no network call, no real account, no personal data), so the same day always reproduces the same values for tests and for the owner previewing what Baymax *would* fill.

Real Garmin data is **out of scope for Block 5**. If it's ever added, option 2 (an unofficial library) is the only realistic zero-cost path given option 1's approval gate and option 3 defeating the point — but only with the owner's explicit, informed sign-off given the account-risk trade-off above, and ideally behind a feature flag so the mock stays available as a fallback. Not decided now; revisit if/when the owner wants real data badly enough to accept that risk.

## Consequences

- **Positive:** Baymax, the habit auto-fill logic, and its tests all work today with zero external dependency, zero credentials, and zero account risk. The provider boundary means swapping in a real implementation later touches one file, not the agent's logic.
- **Negative:** Baymax's output is synthetic until a real provider is chosen and accepted — it demonstrates the pipeline (fetch → fill → notify-free) but doesn't yet reflect the owner's actual Garmin data.
- **Revisit when:** the owner decides the account risk in option 2 is acceptable, or Garmin publishes a genuinely free self-serve developer tier.
