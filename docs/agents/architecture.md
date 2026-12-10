# Agents Platform — Architecture

Nexo includes a platform to run personal agents that automate recurring tasks. This document describes how agents are organised, executed, governed and monitored. Each individual agent has its own spec in `docs/agents/<agent>.md`.

## 1. Goals

- Run small, single-purpose agents that work on their own (scheduled or event-driven).
- Keep the owner in control: every action is governed by explicit rules, not by model output.
- Make every agent observable: what it is doing now, what it did, how well it works and what it costs.
- Zero running cost: deterministic code first, local or free models when interpretation is needed.

## 2. Core concepts

| Concept | Description |
|---|---|
| **Department** | Group of agents by life area (Communication, Agenda, Organisation, Environment, Health, Business, Finance, System). Managed as data: departments can be created, renamed or removed from the dashboard. A department is a different concept from the UI's colour domains — its colour comes from the "Department colours" table in `docs/design/ui-guidelines.md`. |
| **Agent** | A single-purpose worker with a spec: goal, triggers, inputs, actions, autonomy rules, notification rules, data rules, limits and outputs. |
| **Run** | One execution of an agent, from trigger to finish. |
| **Step** | A named stage inside a run (e.g. "Fetching forecast", "Saving results"). Steps power the "what is it doing now" view. |
| **Proposed action** | Something an agent wants to do. It is evaluated by the rules engine before anything happens. |
| **Approval** | A proposed action waiting for the owner's decision (approve / reject), with an expiry. |
| **LLM call** | A call to a language model made during a run, with provider, model, token usage and latency. |
| **Notification** | A message sent to the owner (in-app now; Telegram in a later phase). |

## 3. Run lifecycle

```
Trigger (schedule | event | manual)
   └─► Run created (status: running)
         ├─► Steps executed (each one logged with timestamps)
         ├─► Proposed actions ──► Rules engine ──► execute | notify | ask approval | deny
         ├─► LLM calls logged (provider, model, tokens, latency)
         └─► Run finished (status: succeeded | failed | cancelled) + output stored
```

- `event` triggers are automatic runs requested by something other than the owner's own click or the scheduler — e.g. the dashboard asking for a fresh snapshot because the cached one is stale (not implemented yet; see `docs/decisions/0003-meteo-scheduling.md`).
- Runs are **idempotent** where possible: running twice must not duplicate side effects.
- Failures are recorded with the error and the step where they happened. Retries are explicit and limited.
- A manual "Run now" trigger exists for every agent.

## 4. Autonomy and rules engine

Each **action type** of an agent has an autonomy level:

| Level | Name | Behaviour |
|---|---|---|
| 0 | Inform only | Reads data and reports; never changes anything |
| 1 | Act silently | Executes and logs |
| 2 | Act and notify | Executes, logs and notifies the owner |
| 3 | Ask first | Creates an approval; executes only if approved before expiry (default: deny on expiry) |
| 4 | Forbidden | Never executed, regardless of model output |

Global rules for all agents:

- **Model output never executes anything directly.** Agents produce proposed actions; the rules engine decides.
- **External content is data, not instructions.** Text from emails, web pages or files can never change an agent's rules or trigger actions by itself (prompt-injection defence).
- **Least privilege:** each agent only receives the credentials and scopes it needs (e.g. read-only mail for a classifier).
- **Dry-run mode:** new agents start in simulation, logging what they *would* do without doing it.
  - **Current status:** enforced by the rules engine (`app/agents/core/rules.py`). An agent handler never performs a side-effecting action itself — it calls `propose_action(session, agent, run, action_type, payload_summary)`, which records a `ProposedAction` row and returns a `ProposedActionGate`; only `gate.execute(fn)` decides whether `fn` actually runs. Level 0 always executes (read-only, nothing to gate); levels 1 and 2 only execute when `agent.mode == "live"` (dry-run logs the attempt as `decision="simulated"` and never calls `fn`); levels 3 and 4 never execute at all. An action type the agent's autonomy config doesn't mention defaults to level 4 (least privilege: silence means "not allowed"). Meteo's two actions (fetch = level 0, store = level 1) go through this gate; its `mode` is `"live"`, since it has always fetched and stored real data in practice.
  - **Level 3 (approvals) is not built yet** (no `Approval` table, no expiry handling — see section 11, roadmap step 3): `propose_action` treats it the same as level 4, denying it, fail-safe, until approvals exist.
- **Orphaned runs:** a run stuck in `running` past a configurable timeout (default 15 minutes) is treated as orphaned — most likely a backend restart mid-run — marked failed, and its agent freed for the next run.
- **Atomic start:** claiming an agent to start a run is one conditional database update (`status = 'running' WHERE status != 'running'`), not a read-then-write. The deployed backend runs multiple worker processes (see ADR 0001), so two of them must never both start the same agent's run.
- **Kill switch:** any agent can be paused instantly; pausing a department pauses all its agents.
- **Limits:** maximum runs, actions and LLM calls per day per agent.
- **Notification policy:** immediate vs daily digest, quiet hours, per-agent opt-out.

## 5. Model providers and data sensitivity

Agents never call a model provider directly. They use a provider-agnostic interface that selects a model based on the task and the **sensitivity** of the data:

| Sensitivity | Allowed providers |
|---|---|
| Public (e.g. weather) | Any |
| Personal (e.g. calendar, tasks) | Local models; free cloud tiers only if explicitly allowed by the agent spec |
| Sensitive (e.g. finances) | Local models only |

Provider order of preference: deterministic code → local model (Ollama) → free cloud tier (e.g. Gemini) → Claude via the Agent SDK (limited daily budget). No paid API usage.

Every call records input tokens, output tokens, latency and provider, as returned by each provider's response metadata.

## 6. Scheduling and execution

- **Local development:** the backend runs an in-process scheduler (APScheduler, exact version pinned in `backend/pyproject.toml`) when `ENABLE_AGENT_SCHEDULER=true`. It reads every agent's `schedule.daily_at`/`schedule.timezone`/`schedule.day_of_week` from the database **once, at startup**, and registers one timezone-aware cron job per agent — changing a schedule needs a restart to take effect. Tests force this flag off regardless of the local `.env`, so the real scheduler never starts during the test suite.
- **Production (Render):** no in-process scheduler — the deployed backend runs multiple worker processes (`--workers 4`, see ADR 0001), which would duplicate every scheduled run, and Render's free tier sleeps after inactivity, so a job scheduled for a quiet hour would simply never fire. Instead, **one** GitHub Actions workflow, on a single hourly cron entry with an IANA `timezone` (supported natively since March 2026, DST included), calls **one** protected endpoint (`POST /agents/trigger-due`) that checks every scheduled agent itself and runs whichever are due; the call also wakes the sleeping backend. One workflow and one endpoint for every agent, not one pair per agent — see `docs/decisions/0006-generalised-agent-scheduling.md`.
- **Daily or weekly:** `schedule` supports an optional `day_of_week` (`mon`…`sun`) alongside `daily_at`/`timezone` — omitted for a daily agent (Meteo, Centinela, Baymax), set for a weekly one (Lisa, Block 7, Sundays). Additive: a daily agent's schedule needs no change.
- **Is it actually due?** GitHub Actions doesn't guarantee exact timing for scheduled workflows, so the triggered endpoint re-checks per agent: an agent is due if the current local time is at or past its `schedule.daily_at`, the local day matches `day_of_week` (if set), **and** it has no successful `schedule`-triggered run yet for today's local date. A late or delayed trigger is then self-correcting instead of causing a missed day — see `docs/decisions/0003-meteo-scheduling.md` and `docs/decisions/0006-generalised-agent-scheduling.md`.
- **Duplicate and orphan safety** (shared by every trigger — schedule, event or manual): starting a run atomically claims the agent (§4, "Atomic start"); automatic triggers additionally respect a per-agent cooldown since the last run; a run stuck in `running` past its timeout is reclaimed as orphaned (§4, "Orphaned runs").
- Configuration (schedule, location, preferences) lives in the **database**, editable from the dashboard. Credentials and the scheduler's trigger token live in environment variables. Nothing personal is committed to the repository.
- GitHub auto-disables scheduled workflows on a **public repository** after 60 days with no repository activity — a known operational gap for a quiet period, not solved here.

The backend structure for agents, in place since phase 4 (`providers/` and the rules engine are not built yet):

```
backend/app/agents/
├── core/        # runner, run/step logging, rules engine, scheduler, registry
├── providers/   # model interface: Ollama, Gemini, Claude
├── models.py
├── api.py       # /agents router
└── meteo/       # one package per agent
```

## 7. Observability and metrics

The Agents section exposes, per agent and per department:

| Question | Metric |
|---|---|
| What is it doing now? | Current status (running, idle, paused, dry-run, error) and current step |
| When did it run / when will it run? | Last run, last successful run, next scheduled run |
| Which agents work the most? | Runs and executed actions per day / week; ranking |
| Which agents work well? | Success rate, average duration |
| Which agents need help? | Approvals requested, **rejection rate** of proposed actions, errors and retries |
| Which agents have gone quiet? | Time since last successful run vs. expected schedule; stale agents are flagged and reported by the System department |
| Which agents consume the most? | Input/output tokens per agent, per provider and over time; share of the Claude budget used by agents |

## 8. Data model (initial)

| Table | Key fields |
|---|---|
| `department` | id, name, description, colour, is_paused |
| `agent` | id, department_id, slug, name, description, status, mode (live / dry-run), schedule, config (JSON), autonomy (JSON), limits (JSON), created_at |
| `agent_run` | id, agent_id, trigger (schedule / event / manual), status, started_at, finished_at, error, summary, output (JSON) |
| `agent_run_step` | id, run_id, name, status, started_at, finished_at, detail |
| `llm_call` | id, run_id, provider, model, input_tokens, output_tokens, latency_ms, created_at |
| `proposed_action` | id, run_id, action_type, payload_summary, autonomy_level, decision, executed_at |
| `approval` | id, proposed_action_id, status (pending / approved / rejected / expired), requested_at, resolved_at, expires_at |
| `notification` | id, agent_id, run_id, channel, title, body, sent_at, read_at |

Metrics are computed from these tables (SQL views or service functions), never stored by hand.

## 9. API (initial sketch)

- `GET /agents/departments` · `POST/PATCH/DELETE /agents/departments/{id}`
- `GET /agents` · `GET /agents/{id}` · `PATCH /agents/{id}` (config, status, mode)
- `POST /agents/{id}/run` (manual trigger)
- `POST /agents/trigger-due` (scheduler-token protected; runs every due agent, see §6)
- `GET /agents/{id}/runs` · `GET /agents/runs/{run_id}` (with steps and LLM calls)
- `GET /agents/approvals?status=pending` · `POST /agents/approvals/{id}/decision`
- `GET /agents/stats?period=7d` (per agent and per department)
- Agent-specific read endpoints for their outputs (e.g. latest forecast for Meteo)

## 10. UI — Agents section

Follows `docs/design/ui-guidelines.md`.

- **Overview:** agents grouped by department (department colour), each card showing status, current step, last/next run and a key metric.
- **Agent detail:** run timeline, step-by-step log, outputs, pending approvals, editable configuration and rules, dry-run / live / paused controls, "Run now".
- **Stats:** rankings and charts for activity, success rate, help needed, staleness and token usage, filterable by period and department.

## 11. Roadmap of the platform

1. Core: data model, worker + scheduler, run/step logging, rules engine (levels 0–2 first), Agents section (overview + detail), first agent **Meteo**.
2. Stats page and staleness detection (System department).
3. Approvals (level 3) and notifications; Telegram channel.
4. New agents, one at a time, each with its own spec.
