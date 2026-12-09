# Agent spec — Centinela

| Field | Value |
|---|---|
| **Department** | System |
| **Purpose** | Watch every other scheduled agent and flag the ones that have gone quiet (no successful scheduled run in longer than expected) |
| **Role in the platform** | First System-department agent; the platform's own "is everything still running?" check (architecture.md §7, "Which agents have gone quiet?") |

## 1. Behaviour

### Triggers
- **Schedule:** once a day, at a configurable local time (default **09:30, Europe/Madrid** — after Meteo's own 09:00 run, so a healthy system has already produced at least one fresh run by the time Centinela checks). Same GitHub Actions / in-process scheduler split and duplicate/orphan-run safeguards as every other agent (ADR 0003).
- **Manual:** "Run now" from the agent detail page.

### Inputs
- Every agent's own `schedule` and `config` (read-only) and its run history. No external data, no credentials.

### Checks
For each agent that has a `schedule` configured (agents without one, e.g. manual-only agents, aren't expected to run regularly and are skipped):

1. Find its most recent **succeeded** run with `trigger="schedule"`.
2. If there has never been one, it's **stalled**.
3. Otherwise, it's **stalled** once more than `config["max_quiet_hours"]` (default **27** — one daily cycle plus a grace window) has passed since that run finished.

### Steps (as logged in each run)
1. Scan agents (every agent in the system).
2. Save health report (which agents were checked, which are stalled).
3. Notify stalled agents — only logged when at least one agent is stalled.

### Actions and autonomy
| Action | Level |
|---|---|
| Scan agents | 0 — inform only |
| Save health report | 0 — inform only (the report is Centinela's own run output, not a change to anything else — unlike Meteo's stored snapshot, there's nothing external here worth hiding in dry-run) |
| Notify stalled agents | 2 — act and notify |
| Anything else (pausing agents, changing their config) | 4 — forbidden |

Centinela never modifies another agent — it only reads and reports. The
report itself is always computed and visible, in dry-run or live; only the
notification is gated by mode.

### Notifications
- One notification per run, only when at least one agent is stalled, naming the stalled agents. Delivered through the same per-agent notification policy as any other agent (immediate vs. digest, quiet hours — see `app/agents/core/notifications.py`).

### Data and models
- Sensitivity: **public** (operational metadata about Nexo's own agents, no personal data).
- **No language model** is used: the agent is fully deterministic.
- Starts in **dry-run mode**, like every new agent — the owner switches it to live once satisfied with what it reports.

### Limits and failure handling
- No external calls, so no network timeout handling is needed.
- `running_timeout_minutes`: 10 (generous for a pure database scan).

## 2. Display in Nexo

- **Agents section:** Centinela appears under System with status, current step, last/next run and success rate, like any other agent.
- **Agent detail page:** its run output is the health report (checked agents, stalled agents), visible like any other agent's output.
- **Stats page:** the same staleness check Centinela uses feeds the stats page's "which agents have gone quiet" column, computed live rather than read from Centinela's own stored report — so it's accurate even while Centinela is paused or still in dry-run.

## 3. Acceptance criteria

- With every agent healthy, Centinela's run reports zero stalled agents and sends no notification.
- An agent whose last successful scheduled run is older than its `max_quiet_hours` (or that has never run) shows up in the report, and — once Centinela is in live mode — triggers one notification per run naming it.
- Centinela never changes another agent's status, config or schedule.
- Tests cover: the staleness check itself (never run, recently run, overdue), the report shape, and that a notification is only proposed when something is actually stalled.

## 4. Future improvements

- **Per-agent thresholds in the UI:** `max_quiet_hours` is already configurable per agent via `config`, but there's no UI for it yet (same gap as every other agent's config today).
- **Escalation:** repeat notifications if an agent stays stalled for several days in a row, instead of one per Centinela run.
