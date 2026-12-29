# Architecture decisions

Short ADRs: context, decision, consequences. One file per decision, numbered sequentially.

- [0001 — Free-tier hosting for phase 3](0001-free-tier-hosting.md)
- [0002 — Weather endpoint as a temporary bridge until the Meteo agent](0002-weather-endpoint-as-temporary-bridge.md)
- [0003 — Meteo scheduling: triggers, GitHub Actions cron and duplicate-run safety](0003-meteo-scheduling.md)
- [0004 — Mobile navigation: bottom tab bar + More](0004-mobile-navigation.md)
- [0005 — Telegram as a second notification channel (send-only)](0005-telegram-notifications.md)
- [0006 — Generalised agent scheduling: one hourly trigger for every agent](0006-generalised-agent-scheduling.md)
- [0007 — Garmin integration: provider interface, mock for now](0007-garmin-integration.md)
- [0008 — Approvals (level 3): real decisions, not a stub](0008-approvals.md)
- [0009 — Agent messaging: fixed pairs, not a pub/sub broker](0009-agent-messaging.md)
- [0010 — LLM provider strategy: Gemini free tier, Ollama for everything private](0010-llm-provider-strategy.md)
- [0011 — The local worker: a standalone script, not a backend process](0011-local-worker.md)
- [0012 — Centinela v2: a fixed playbook catalogue, and "stalled" redefined against the schedule](0012-centinela-playbooks.md)
- [0013 — External watchdog: a GitHub Actions health check, not an agent](0013-external-watchdog.md)
- [0014 — Test database isolation: a recreated database per run, guarded](0014-test-database-isolation.md)
- [0015 — Pat reads Gmail over IMAP from the local worker, with an app password](0015-pat-gmail-imap-local-worker.md)
- [0016 — Florentino's sources: Greenhouse/Lever, Adzuna opt-in, GDELT for news](0016-florentino-sources.md)
- [0017 — Apple Health ingestion: an iOS Shortcut pushes daily totals](0017-apple-health-ingestion.md)
- [0018 — Redesign navigation: pill nav, quick-action rail, bottom bar](0018-redesign-navigation.md)
- [0019 — A fallback weather provider for Meteo, behind the same interface](0019-meteo-fallback-provider.md)
- [0020 — Remove the desktop quick-action rail](0020-remove-quick-action-rail.md)
