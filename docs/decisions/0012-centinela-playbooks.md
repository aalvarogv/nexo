# ADR 0012 — Centinela v2: a fixed playbook catalogue, and "stalled" redefined against the schedule

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

Centinela (Block 5) only reported: it flagged an agent as stalled and sent one notification, never touching anything. Block 6 asked for it to act a little — retry a failed run, release a stuck run, circuit-break an agent failing repeatedly, re-trigger the scheduler, and later offer to re-enable a pause it caused itself (`.claude/progress.md`'s Block 6 scope) — while staying inside the same rules-engine/autonomy-level machinery every other agent uses (architecture.md §4).

Doing that exposed a problem in v1's own definition of "stalled": `last_success_at is None → stalled = True`, unconditionally. That's fine for a report nobody acts on, but once an action is wired to it, it means:

- A **brand-new agent** reads as stalled from the moment it's created — before its first scheduled occurrence has even arrived — because it, too, has never had a successful run. Acting on that would retrigger agents that never missed anything.
- A **weekly** agent (Lisa, Block 13) would read as stalled on six days out of seven, since the only exception was "within `max_quiet_hours` of its last success," not "has it missed its own next occurrence."
- Caught during this block's work: a test that only created an unrelated agent ended up **retriggering Meteo and Baymax for real** (a real HTTP call to Open-Meteo, observed in a test run) — because both are seeded with no run history yet in a fresh test database, and the v1 definition called that "stalled" too.

## Decision

**"Stalled" becomes schedule-relative, not a rolling quiet window.** `app.agents.core.health.check_agent_health` now asks "was this agent *due*, and for how long" via `app.agents.core.scheduler.most_recent_due_at` — the same daily/weekly day-and-time matching the scheduler itself uses to decide when to run an agent (`is_due`), just looking backward for the most recent occurrence instead of forward for the next one. An agent is stalled only once there's no successful `trigger="schedule"` run since that occurrence, *and* `config["stall_grace_minutes"]` (default 60) has elapsed past it. Two consequences fall out of this directly:

- `most_recent_due_at` never returns an occurrence older than the agent's own `created_at`. A freshly created agent is simply not due yet — not "stalled with a pass" — until its schedule actually produces a first occurrence after it existed. This is what stops the Meteo/Baymax leak above, with no special-casing in Centinela itself.
- A weekly agent's "most recent occurrence" is last week's matching day, so it stays non-stalled all week once it's succeeded there — not just within a multi-day `max_quiet_hours` someone has to keep retuning per cadence.

A **paused** agent is never stalled — pausing is deliberate, and Centinela already has its own, separate handling for a pause it caused itself (see below). `max_quiet_hours` is retired in favour of `stall_grace_minutes`; nothing else referenced the old key.

**A fixed, inspectable playbook, not a model deciding what to do.** `app.agents.centinela.playbooks.decide_playbook_action` is a pure function from a `HealthScenario` to one of exactly four actions (`retrigger_schedule`, `circuit_breaker_pause`, `propose_reenable`, `none`) — the same shape `app.agents.core.evals` scores for every other agent's decision logic. Checked in order: a paused agent is left alone (except a Centinela-caused pause past its 24h cooldown, which becomes a re-enable candidate); 3+ consecutive failed runs circuit-breaks regardless of staleness; a still-stalled agent gets retriggered, capped at once per agent per day. An optional LLM diagnosis can suggest one of the same four names, informationally (level 0) — its response model's field is typed to the same literal, so it cannot recommend anything outside the catalogue even if the prompt is somehow turned against it. The rules engine (`propose_action`/`ProposedActionGate`), not the playbook function or the diagnosis, is what actually gates every side effect, exactly as for every other agent.

**A retrigger *is* the missed scheduled run, not a side event.** The nested call is `run_agent(session, scanned_agent, trigger="schedule")`, not `"event"`. A success this way satisfies `last_successful_schedule_run` exactly like the real scheduler would have, so the agent stops reading as stalled on Centinela's very next scan — it isn't just silencing the symptom until a human notices again. The once-per-day cap (`retrigger_proposed_today`, checked against Centinela's own `ProposedAction` history) only matters for the case that *doesn't* self-resolve this way: the retrigger itself fails or hits a transient guard (target already running, in cooldown, paused, unregistered). Those guard exceptions (`AgentPausedError`, `AgentNotRegisteredError`, `AgentAlreadyRunningError`, `AgentCooldownError` — all `RuntimeError`) are caught around the nested `run_agent` call and recorded as the playbook action's outcome; they are an ordinary state to report, never a failure of Centinela's own run. A genuine failure inside the retriggered agent's own handler never reaches this catch at all — `run_agent` already caught it one level in, logging that agent's own run as failed.

## Consequences

- **Positive:** a brand-new or weekly agent no longer gets falsely acted on, in tests or in production — fixed at the definition, not patched around in Centinela's own code.
- **Positive:** the stats page's `is_stalled` column (shared via the same `check_agent_health`) gets the same, more accurate definition for free.
- **Positive:** a retrigger genuinely resolves the stalled state it was reacting to, instead of needing a separate mechanism to notice the retry succeeded.
- **Negative:** `stall_grace_minutes` is a new, small window to reason about alongside each agent's own `daily_at`/`day_of_week` — one more schedule-shaped config key, though it only matters once Centinela acts on it (nothing did, in v1).
- **Known gap:** the once-per-day retrigger cap is a UTC calendar-day boundary, not the agent's own schedule timezone — adequate as a hammering guard, not exact. `app.agents.core.evals` has no seeded eval cases for Centinela yet (`register_eval_scorer("centinela")` exists; the 20-30 synthetic cases themselves don't) — deferred, not blocking this block's scope.
