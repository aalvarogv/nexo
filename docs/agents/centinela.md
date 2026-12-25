# Agent spec — Centinela

| Field | Value |
|---|---|
| **Department** | System |
| **Purpose** | Watch every other scheduled agent, flag the ones that have gone quiet, and — v2 — run a small, deterministic playbook against the ones it can actually help (retrigger, circuit-break, offer to re-enable) |
| **Role in the platform** | First System-department agent; the platform's own "is everything still running, and can it heal itself a little?" check (architecture.md §7, "Which agents have gone quiet?") |

## 1. Behaviour

### Triggers
- **Schedule:** once a day, at a configurable local time (default **09:30, Europe/Madrid** — after Meteo's own 09:00 run, so a healthy system has already produced at least one fresh run by the time Centinela checks). Same GitHub Actions / in-process scheduler split and duplicate/orphan-run safeguards as every other agent (ADR 0003).
- **Manual:** "Run now" from the agent detail page.

### Inputs
- Every agent's own `schedule` and `config` (read-only) and its run history. No external data, no credentials.

### Checks — what "stalled" means (v2)
For each agent that has a `schedule` configured (agents without one, e.g. manual-only agents, aren't expected to run regularly and are skipped) and that isn't currently **paused** (pausing is deliberate, never flagged):

1. Find the agent's most recent due occurrence of its own schedule — daily or weekly (`app.agents.core.scheduler.most_recent_due_at`), the same day/time matching the scheduler itself uses to decide when to run it, just looking backward instead of forward. An occurrence that would fall before the agent was even created doesn't count — a brand-new agent is never flagged before it's had its first real chance.
2. If no **succeeded** run with `trigger="schedule"` has finished at or after that occurrence, *and* `config["stall_grace_minutes"]` (default **60** — absorbs ordinary lateness: a slow GitHub Actions runner, a backend asleep on Render's free tier) has elapsed since it, the agent is **stalled**.

An agent can also set `config["notify_after_minutes"]`, a separate, higher bar for the *notification* only (see Notifications below) — it still shows up in the report's own "stalled" list, and is still eligible for the playbooks below, right at the usual grace period. Meteo sets this to **720** (12h): its own schedule already retries once within the first hour (`app.agents.meteo`'s `retry_minutes`), so only a rate-limit episode lasting several hours is actually worth telling the owner about.

This replaced v1's rolling "more than `max_quiet_hours` since the last success" window: that definition flagged a never-run agent as stalled from the instant it was created, and would eventually flag a *weekly* agent (like Lisa) as stalled on every one of its six quiet days in between. Being schedule-relative fixes both — see `docs/decisions/0012-centinela-playbooks.md`.

### Playbooks (v2)
Decided purely from the health scenario above (`app.agents.centinela.playbooks.decide_playbook_action` — the function `app.agents.core.evals` scores), in this fixed order:

1. **Paused agent:** left alone, except one Centinela itself paused (see Circuit breaker below) for more than 24h — that's the only case eligible for step 4.
2. **3+ consecutive failed runs** (regardless of staleness): **circuit-break** — pause the agent (`config["paused_by_centinela"] = true`, with a timestamp) so it stops burning runs on a problem that needs a human.
3. **Stalled, not yet retried today, and not a transient failure:** **retrigger** — run the agent for real, with `trigger="schedule"`, standing in for the missed scheduled run (not a one-off event: a success this way satisfies `last_successful_schedule_run` exactly like the scheduler's own run would, so the agent stops reading as stalled — it isn't just masking the symptom until the next scan). At most once per agent per day: if it's still stalled after that (the retrigger itself failed, or hit a transient guard like the target already running), Centinela doesn't keep retrying — the per-run "Notify stalled agents" step (below) already covers it every time it checks. Skipped entirely when the agent's most recent finished run failed with a transient error (`AgentRun.retryable` — a 429, timeout or network blip, see `app.agents.core.errors.RetryableFetchError` and docs/agents/meteo.md): retriggering it would just be another attempt against the same rate limit or outage, not something worth a corrective action.
4. **A Centinela-initiated pause past its 24h cooldown:** **propose re-enable** — a level-3 proposal (approvals inbox) the owner has to approve; Centinela never re-enables an agent on its own.
5. Otherwise: **none**.

An optional LLM diagnosis (`config["llm_diagnosis_enabled"]`, off by default) can additionally suggest one of these four actions with a reasoning string, shown alongside the playbook entry — purely informational (level 0): it never changes what Centinela actually does, enforced by its response model only accepting one of the catalogue's own action names.

### Steps (as logged in each run)
1. Scan agents (every agent in the system).
2. Playbook: `<agent name>` — one step per agent a playbook action was proposed for.
3. Check local worker (whether the oldest "waiting" item — a pending private `LlmJob`, or a Pat draft approved but not yet written to Gmail, whichever is older — has waited past the offline threshold, `LOCAL_WORKER_OFFLINE_HOURS`, default 18 hours: `app.agents.core.llm.check_local_worker_health`). An idle queue with nothing waiting is never flagged, no matter how long the worker has been off.
4. Save health report (which agents were checked, which are stalled, which playbook actions were proposed and their outcome, plus the local worker's status).
5. Notify stalled agents — only logged when at least one agent is stalled.
6. Notify local worker offline — only logged the first time a given job/draft crosses the threshold, not on every run it stays unresolved (see Notifications below).

### Actions and autonomy
| Action | Level |
|---|---|
| Scan agents | 0 — inform only |
| Save health report | 0 — inform only (the report is Centinela's own run output, not a change to anything else — unlike Meteo's stored snapshot, there's nothing external here worth hiding in dry-run) |
| Notify stalled agents | 2 — act and notify |
| Retrigger schedule | 2 — act and notify |
| Circuit-breaker pause | 2 — act and notify |
| Propose re-enable | 3 — approval required |
| Notify local worker offline | 2 — act and notify |
| Anything else (changing another agent's config or schedule directly) | 4 — forbidden |

Beyond this catalogue, Centinela never modifies another agent. The report
itself is always computed and visible, in dry-run or live; only the
executions and notifications are gated by mode.

### Notifications
- One combined notification per run, only when at least one agent is both stalled and past its own `notify_after_minutes` (default: the same moment it becomes stalled), naming those agents — same as v1, plus that per-agent delay.
- One additional notification per playbook action Centinela actually executes (retrigger, circuit-break), named for the action and the target agent.
- One notification per local-worker-offline **episode**, naming since when: the first run where the oldest waiting job/draft crosses the threshold notifies; as long as that same item stays unresolved, later runs see it's already been notified (checked against Centinela's own past `notify_local_worker_offline` actions, keyed by the item's id — same pattern as `retrigger_proposed_today`) and stay silent. Once the worker picks that item up (or it's otherwise resolved), the episode ends with no separate "back online" notification; a different item crossing the threshold later starts a new episode. The same `offline`/`pending_since` signal is exposed live to any screen via `GET /agents/llm-jobs/status` — Florentino's own cover-letter screen consumes it (`docs/agents/florentino.md` "Display in Nexo"). Mourinho's optional LLM rewrite has no "pending" UI state yet (off by default, its deterministic draft always shows immediately), so it doesn't consume this endpoint today.
- All delivered through the same per-agent notification policy as any other agent (immediate vs. digest, quiet hours — see `app/agents/core/notifications.py`).

### Data and models
- Sensitivity: **public** (operational metadata about Nexo's own agents, no personal data) — the optional diagnosis call is routed accordingly.
- Deterministic by default; the LLM diagnosis is opt-in and inform-only (see Playbooks above).
- Starts in **dry-run mode**, like every new agent — the owner switches it to live once satisfied with what it reports.

### Limits and failure handling
- No external calls of its own; a retrigger's nested `run_agent` call runs inside Centinela's own run and can take as long as the retriggered agent's own run does — `running_timeout_minutes` accounts for that.
- A nested retrigger's "ordinary" failures (the target is paused, already running, in cooldown, or unregistered) are caught and recorded as the playbook action's outcome, never left to fail Centinela's own run. A genuine failure inside the retriggered agent's own handler is already caught by that agent's own `run_agent` call (its run is logged as failed) and likewise never propagates into Centinela's.
- `running_timeout_minutes`: 10.

## 2. Display in Nexo

- **Agents section:** Centinela appears under System with status, current step, last/next run and success rate, like any other agent.
- **Agent detail page:** its run output is the health report (checked agents, stalled agents, playbook actions and their outcome), visible like any other agent's output.
- **Stats page:** the same staleness check Centinela uses feeds the stats page's "which agents have gone quiet" column, computed live rather than read from Centinela's own stored report — so it's accurate even while Centinela is paused or still in dry-run.

## 3. Acceptance criteria

- With every agent healthy, Centinela's run reports zero stalled agents and sends no notification.
- An agent due and past its grace window (whether or not it's ever succeeded before) shows up in the report, and — once Centinela is in live mode — triggers one notification per run naming it.
- A retrigger actually re-runs the target agent, at most once per agent per day; a circuit breaker pauses an agent after 3 consecutive failures; a Centinela-initiated pause only offers to re-enable after 24h, and only as a level-3 proposal.
- Centinela never changes another agent's status, config or schedule outside this catalogue, and never re-enables one on its own.
- Tests cover: the staleness check itself (not yet due, due within grace, due past grace, a weekly agent mid-week, never-succeeded past due, a paused agent), the playbook decision function for every branch including a transient failure, a real retrigger against a registered agent (provider mocked), the once-per-day retrigger cap, the `notify_after_minutes` delay, and that notifications are only proposed when something actually happened.

## 4. Future improvements

- **Per-agent thresholds in the UI:** `stall_grace_minutes` and `notify_after_minutes` are already configurable per agent via `config`, but there's no UI for either yet (same gap as every other agent's config today).
- **Escalation:** escalate (not just repeat) a notification if an agent stays stalled for several days in a row, instead of treating every day the same.
