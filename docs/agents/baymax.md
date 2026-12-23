# Agent spec — Baymax

| Field | Value |
|---|---|
| **Department** | Health |
| **Purpose** | Sync the owner's daily sleep, steps and workout summary from Garmin, and automatically fill any habit linked to one of those metrics |
| **Role in the platform** | First agent outside Environment/System; validates a second real data source feeding the new Habits module, and the write-side of the autonomy levels (level 1, not just level 0/2 like Meteo and Centinela) |

## 1. Behaviour

### Triggers
- **Schedule:** once a day, at a configurable local time (default **07:00, Europe/Madrid**) — before the owner's day starts, so linked habits are already filled by the time the Today screen is checked. Runs through the shared `POST /agents/trigger-due` sweep (see ADR 0006), not a dedicated endpoint.
- **Manual:** "Run now" from the agent detail page.
- **Event:** none. Baymax has no dashboard-driven refresh — unlike Meteo's forecast, there is nothing time-sensitive enough during the day to justify one.

### Inputs
- **Garmin daily summary** for the current local date, from a `GarminProvider` (`app/agents/baymax/provider.py`). The only implementation today is `MockGarminProvider`: deterministic fake sleep hours, steps and workout-logged flag, derived from a hash of the date — no network call, no real account. See ADR 0007 for why a real Garmin integration is out of scope for now.
- **Linked habits**: every `Habit` row (see the Habits module) whose `auto_fill_source` is one of `steps`, `sleep_hours` or `workout`. Linking is the owner's choice when creating or editing a habit — Baymax itself never creates habits.

### Steps (as logged in each run)
1. Fetch daily summary (from the Garmin provider).
2. Fill linked habits.

### Actions and autonomy
| Action | Level |
|---|---|
| Fetch daily summary | 0 — inform only |
| Fill habit entries | 1 — act silently |
| Anything else (tasks, messages, external changes, habits it isn't linked to) | 4 — forbidden |

Filling habit entries is one proposed action per run, covering every linked habit at once (like Centinela's `notify_stalled_agents`) — not one action per habit. A numeric habit's entry is marked done once the synced value reaches its target (`value >= habit.target`); a boolean habit linked to `workout` is marked done when Garmin reports a workout logged that day. Writing is idempotent: re-running the same local day overwrites that day's entry instead of duplicating it.

### Notifications
- **None.** Baymax does not send Telegram messages or ask for approvals — filling a habit entry is informational, not something that needs the owner's attention like Centinela's stalled-agent alert.

### Data and models
- Sensitivity: **personal** (health data), but the only implementation today is synthetic mock data — nothing real leaves or enters the system yet.
- **No language model** is used: fully deterministic, like every other agent so far.
- New agents start in **dry-run** (architecture.md §4): while dry-run, `fill_habit_entries` is simulated and no `HabitEntry` row is ever written — the owner can review what Baymax *would* fill (via the run's logged step detail and output) before switching it to live.

### Limits and failure handling
- The mock provider cannot fail (no network call) — a run only fails if the database write itself fails, same as any other agent.
- If no successful run in the expected window, Centinela (System department) flags Baymax as stalled, the same as any other scheduled agent.

## 2. Display in Nexo

- **Today screen — Habits card:** see the Habits module's own display (a `MetricCard` plus today's habits, each showing whether it was auto-filled or needs a manual check-in).
- **Agents section:** Baymax appears under Health with status, current step, last/next run and success rate, same as every other agent.

## 3. Acceptance criteria

- With a habit linked to `steps` and a target of (e.g.) 8,000, running Baymax in live mode creates or updates that day's `HabitEntry` with `done = (synced steps >= 8,000)`.
- With a boolean habit linked to `workout`, running Baymax marks it done exactly when the synced summary reports a workout logged.
- In dry-run mode, running Baymax never creates or changes a `HabitEntry` row.
- Running Baymax twice on the same local day updates the same `HabitEntry` row rather than creating a second one.
- A habit with no `auto_fill_source` is never touched by Baymax.
- Tests cover: the mock provider's determinism (same date → same values), the fill logic for both habit types, dry-run vs. live behaviour, and idempotent re-runs.

## 4. Future improvements

- **Real Garmin data:** see ADR 0007 for the options considered and why they're deferred.
- **More linked metrics:** resting heart rate, body battery, or stress score, once a real provider exists to supply them meaningfully (the mock could grow these too, but there's no numeric habit type asking for them yet).
- **Apple Health ingestion is already in place** (ADR 0017, `docs/integrations/apple-health-shortcut.md`). An iOS Shortcut posts daily totals to `POST /api/v1/health/ingest`, and they are stored in `health_sample`: steps, active energy, exercise minutes, sleep minutes, resting heart rate and HRV. Baymax doesn't read them yet. Baymax v2 (Block 12) will build its baselines and readiness signal on this table, through a provider that reads `health_sample` in place of the mocked Garmin one.
