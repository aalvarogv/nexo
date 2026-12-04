# ADR 0002 — Weather endpoint as a temporary bridge until the Meteo agent

- **Status:** Superseded by the Meteo agent (see `docs/agents/meteo.md` and ADR 0003). The `WeatherCard` now reads `GET /agents/meteo/forecast`; the bridge endpoint, its models and its tests have been removed.
- **Date:** 2026-12-02

## Context

During phase 2, a weather integration was built following the original roadmap, where weather was a standalone module:

- `backend/app/api/routes/weather.py` calls Open-Meteo synchronously on every request, with Madrid coordinates hard-coded.
- `WeatherCurrent`, `WeatherDaily` and `WeatherPublic` are response models only; no snapshot or history is persisted.
- The frontend `WeatherCard` reads this endpoint directly.

The roadmap has since been updated: weather will be provided by **Meteo**, the first agent of the agents platform (phase 3). Meteo requires features the current endpoint does not have and should not have: configurable location with geocoding, a three-day forecast with hourly detail and apparent temperature, persisted snapshots, run and step logging, and staleness detection (see `docs/agents/meteo.md` and `docs/agents/architecture.md`).

## Decision

1. Keep the current `/weather/` endpoint as a **temporary bridge** so the "Today" screen shows real weather until Meteo exists.
2. **Freeze it:** no new features (location, geocoding, multi-day forecast, history). Only bug fixes.
3. When Meteo is built in phase 3:
   - Reuse `weatherCode.ts` (WMO code → icon/label mapping) and the `WeatherCard` pattern (MetricCard + Suspense + skeleton + error state with retry). Only its data source changes, to Meteo's latest snapshot endpoint.
   - Use the fetch logic in `weather.py` as the starting point of Meteo's fetch step.
   - Remove the bridge endpoint and its tests (`test_weather.py`), or adapt them, once the WeatherCard reads from Meteo.

## Consequences

- **Positive:** the "Today" screen is useful now; no effort is spent on features that would be discarded; the migration path to Meteo is explicit and reuses the frontend work.
- **Negative:** for a period, weather data lives outside the agents platform (no run history, no stats, fixed location).
- **Follow-up:** remove or adapt the bridge as part of phase 3 and mark this ADR as superseded by the Meteo implementation.
