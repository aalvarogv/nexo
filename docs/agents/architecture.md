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

### Automation vs. agent

- **Automation:** deterministic, scheduled, no judgement involved (e.g. a data sync, a health check).
- **Agent:** perceives context from several sources, decides with judgement (an LLM where the input is unstructured), and acts within its autonomy levels (§4) — anything irreversible goes through approval (level 3).
- **Principle: deterministic core, LLM at the edges.** LLMs interpret text and draft; code computes numbers, validates structured LLM output against a schema, and executes. Agents can only call whitelisted tools. LLMs never invent figures — they write only from facts code has already computed.

Every agent in the catalogue (§12) is, by this definition, an agent, not an automation — even the ones that are still fully deterministic today (Meteo, Centinela, Baymax): they already perceive context and decide within autonomy levels, judgement just hasn't needed an LLM yet. A plain cron job with no proposed actions and no autonomy levels (e.g. the external watchdog, `docs/decisions/0013-external-watchdog.md`) is an automation, not an agent, and is not listed in the catalogue.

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
- **Whitelisted tools:** an agent can only call the tools explicitly listed in its spec (`docs/agents/<agent>.md`) — never an arbitrary function the model names. Enforced in code (the agent handler), not by prompting.
- **Dry-run mode:** new agents start in simulation, logging what they *would* do without doing it.
  - **Current status:** enforced by the rules engine (`app/agents/core/rules.py`). An agent handler never performs a side-effecting action itself — it calls `propose_action(session, agent, run, action_type, payload_summary, payload)`, which records a `ProposedAction` row and returns a `ProposedActionGate`; only `gate.execute(fn)` decides whether `fn` actually runs inline. Level 0 always executes (read-only, nothing to gate); levels 1 and 2 only execute when `agent.mode == "live"` (dry-run logs the attempt as `decision="simulated"` and never calls `fn`); level 4 never executes. An action type the agent's autonomy config doesn't mention defaults to level 4 (least privilege: silence means "not allowed"). Meteo's two actions (fetch = level 0, store = level 1) go through this gate; its `mode` is `"live"`, since it has always fetched and stored real data in practice.
  - **Level 3 (approvals), built in Block 6** (`docs/decisions/0008-approvals.md`): creates a pending `Approval` row instead of executing `fn` inline — `fn` is never the real effect for level 3, since an approval can be decided long after the request that proposed it. The real effect lives in a separately registered **action executor** (`app/agents/core/executors.py`), which `POST /agents/approvals/{id}/decision` calls, with the (optionally edited) `ProposedAction.payload`, once approved. Expiry ("deny on expiry") is swept lazily, not by its own scheduled job, and also enforced at decision time: a late approve/reject is refused with 409. An edit is only accepted for an action type that registers a Pydantic `payload_model` with its executor, and is validated against it, read-only fields included (422 with field errors otherwise); the approval keeps `original_payload` and `edited_payload` for the audit trail. A decision is one transaction (conditional claim, executor, final status); an executor that raises leaves no effect and the approval ends as `failed`. Every new approval creates an in-app notification linking to it. See the ADR.
- **Orphaned runs:** a run stuck in `running` past a configurable timeout (default 15 minutes) is treated as orphaned — most likely a backend restart mid-run — marked failed, and its agent freed for the next run.
- **Atomic start:** claiming an agent to start a run is one conditional database update (`status = 'running' WHERE status != 'running'`), not a read-then-write. The deployed backend runs multiple worker processes (see ADR 0001), so two of them must never both start the same agent's run.
- **Kill switch:** any agent can be paused instantly; pausing a department pauses all its agents.
- **Limits:** maximum runs, actions and LLM calls per day per agent.
- **Notification policy:** immediate vs daily digest, quiet hours, per-agent opt-out.

## 5. Model providers and data sensitivity

Agents never call a model provider directly. They call `app.agents.core.llm.request_completion(..., sensitivity=...)`, which routes on a binary **sensitivity** — built in Block 6, see `docs/decisions/0010-llm-provider-strategy.md`:

| Sensitivity | Routing |
|---|---|
| `"public"` (e.g. weather classification, agent health data) | Hosted provider (Gemini free tier), called synchronously; logged as an `llm_call` |
| `"private"` (mail, health data, the CV) | Queued as an `llm_job` for the local worker (`worker/ollama_worker.py`, `docs/decisions/0011-local-worker.md`) — the backend can't reach the owner's own machine, so nothing runs inline; `request_completion` returns `None` immediately |

Every call that does run inline (the public path) records input tokens, output tokens, latency and provider on an `llm_call` row, read from the provider's own response metadata — never estimated. A result that fails to validate against the caller's expected Pydantic model is treated as no result, the same as a provider outage, never retried blindly into whatever text came back.

**Mail is the exception to the queue (Block 7, ADR 0015).** An `llm_job` prompt is stored in Neon and travels through Render, so a mail body must never become one. Pat's private model step runs inside the local mail worker (`worker/pat_mail_worker.py`), which reads Gmail, analyses each message on the owner's machine (deterministic rules first, Ollama only below the confidence threshold) and posts only the reduced result to `POST /agents/pat/mail/ingest`. The same rule applies to any future agent whose raw input is private text too sensitive to store even transiently.

## 6. Scheduling and execution

- **Local development:** the backend runs an in-process scheduler (APScheduler, exact version pinned in `backend/pyproject.toml`) when `ENABLE_AGENT_SCHEDULER=true`. It reads every agent's `schedule.daily_at`/`schedule.timezone`/`schedule.day_of_week` from the database **once, at startup**, and registers one timezone-aware cron job per agent — changing a schedule needs a restart to take effect. Tests force this flag off regardless of the local `.env`, so the real scheduler never starts during the test suite.
- **Production (Render):** no in-process scheduler — the deployed backend runs multiple worker processes (`--workers 4`, see ADR 0001), which would duplicate every scheduled run, and Render's free tier sleeps after inactivity, so a job scheduled for a quiet hour would simply never fire. Instead, **one** GitHub Actions workflow, on a single hourly cron entry with an IANA `timezone` (supported natively since March 2026, DST included), calls **one** protected endpoint (`POST /agents/trigger-due`) that checks every scheduled agent itself and runs whichever are due; the call also wakes the sleeping backend. One workflow and one endpoint for every agent, not one pair per agent — see `docs/decisions/0006-generalised-agent-scheduling.md`.
- **Daily or weekly:** `schedule` supports an optional `day_of_week` (`mon`…`sun`) alongside `daily_at`/`timezone` — omitted for a daily agent (Meteo, Centinela, Baymax), set for a weekly one (Lisa, Block 7, Sundays). Additive: a daily agent's schedule needs no change.
- **Is it actually due?** GitHub Actions doesn't guarantee exact timing for scheduled workflows, so the triggered endpoint re-checks per agent: an agent is due if the current local time is at or past its `schedule.daily_at`, the local day matches `day_of_week` (if set), **and** it has no successful `schedule`-triggered run yet for today's local date. A late or delayed trigger is then self-correcting instead of causing a missed day — see `docs/decisions/0003-meteo-scheduling.md` and `docs/decisions/0006-generalised-agent-scheduling.md`.
- **Duplicate and orphan safety** (shared by every trigger — schedule, event or manual): starting a run atomically claims the agent (§4, "Atomic start"); automatic triggers additionally respect a per-agent cooldown since the last run; a run stuck in `running` past its timeout is reclaimed as orphaned (§4, "Orphaned runs").
- Configuration (schedule, location, preferences) lives in the **database**, editable from the dashboard. Credentials and the scheduler's trigger token live in environment variables. Nothing personal is committed to the repository.
- GitHub auto-disables scheduled workflows on a **public repository** after 60 days with no repository activity — a known operational gap for a quiet period, not solved here.

The backend structure for agents, in place since phase 4:

```
backend/app/agents/
├── core/        # runner, run/step logging, rules engine, scheduler, registry,
│                # approvals, messaging, llm (sensitivity routing)
├── providers/   # model interface: Gemini (hosted), Ollama (shape only — see §5)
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
| How accurate is its decision logic? | Eval accuracy (`app.agents.core.evals`, Block 6 onward — fraction of the agent's synthetic eval cases whose most recent run passed; `None`, not 0%, until it has at least one registered case) |

## 8. Data model (initial)

| Table | Key fields |
|---|---|
| `department` | id, name, description, colour, is_paused |
| `agent` | id, department_id, slug, name, description, status, mode (live / dry-run), schedule, config (JSON), autonomy (JSON), limits (JSON), created_at |
| `agent_run` | id, agent_id, trigger (schedule / event / manual), status, started_at, finished_at, error, summary, output (JSON) |
| `agent_run_step` | id, run_id, name, status, started_at, finished_at, detail |
| `llm_call` | id, run_id, provider, model, input_tokens, output_tokens, latency_ms, created_at |
| `llm_job` | id, agent_id, run_id, prompt, response_schema (JSON), status (pending / claimed / done / failed), result (JSON), error, created_at, claimed_at, completed_at, attempts (expired leases — a claim older than the lease returns to pending, failing on the third; ADR 0011) |
| `proposed_action` | id, run_id, action_type, payload_summary, payload, autonomy_level, decision (includes `failed`), executed_at, error |
| `approval` | id, proposed_action_id, status (pending / approved / rejected / expired / failed), requested_at, resolved_at, expires_at, original_payload (JSON), edited_payload (JSON, null if untouched) |
| `agent_message` | id, from_agent_id, to_agent_id, event_type, payload (JSON), created_at, consumed_at |
| `eval_case` | id, agent_slug, name, input (JSON), expected (JSON), created_at |
| `eval_result` | id, eval_case_id, run_at, actual (JSON), passed |
| `notification` | id, agent_id, run_id, approval_id (null unless it announces an approval), sensitivity (public / private: whether the body may reach an external channel), channel, title, body, sent_at, read_at |

Metrics are computed from these tables (SQL views or service functions), never stored by hand.

## 9. API (initial sketch)

- `GET /agents/departments` · `POST/PATCH/DELETE /agents/departments/{id}`
- `GET /agents` · `GET /agents/{id}` · `PATCH /agents/{id}` (config, status, mode)
- `POST /agents/{id}/run` (manual trigger)
- `POST /agents/trigger-due` (scheduler-token protected; runs every due agent, see §6)
- `GET /agents/{id}/runs` · `GET /agents/runs/{run_id}` (with steps and LLM calls)
- `GET /agents/approvals?status=pending&agent_id=…` · `POST /agents/approvals/{id}/decision`
- `GET /agents/stats?period=7d` (per agent and per department)
- Agent-specific read endpoints for their outputs (e.g. latest forecast for Meteo)

## 10. UI — Agents section

Follows `docs/design/ui-guidelines.md`.

- **Overview:** agents grouped by department (department colour), each card showing status, current step, last/next run and a key metric.
- **Agent detail:** run timeline, step-by-step log, outputs, pending approvals, editable configuration and rules, dry-run / live / paused controls, "Run now".
- **Stats:** rankings and charts for activity, success rate, help needed, staleness and token usage, filterable by period and department.

## 11. Roadmap of the platform

1. Core: data model, worker + scheduler, run/step logging, rules engine (levels 0–2 first), Agents section (overview + detail), first agent **Meteo**. Done.
2. Stats page and staleness detection (System department); second agent **Centinela**. Done.
3. Telegram channel (send-only, ADR 0005); Health department, Habits module and third agent **Baymax**. Done.
4. Agent platform v2: approvals (level 3), agent messaging, LLM provider layer, local worker, evals framework, Centinela v2 (Block 6).
5. New agents, one at a time, each with its own spec and eval set — see the agent catalogue (§12) and the interaction map (§13) for the full list and how they connect.

## 12. Agent catalogue

| Agent | Department | Role | Key autonomy levels | Spec |
|---|---|---|---|---|
| **Meteo** | Environment | Forecast sync; v2 adds an actionable daily brief and trip detection | fetch = 0, store = 1 | `docs/agents/meteo.md` |
| **Centinela** | System | Detects scheduled agents gone quiet; v2 adds a playbook-driven response | report = 0, notify = 2, re-enable a paused agent = 3 | `docs/agents/centinela.md` |
| **Baymax** | Health | Syncs Garmin data (mocked) and fills linked habits; v2 ingests real Apple Health data and computes a readiness signal | fetch = 0, fill habit entries = 1 | `docs/agents/baymax.md` |
| **Pat** | Communication | Reads Gmail (IMAP, on the local worker only — ADR 0015), classifies/summarises, extracts dates/tasks; 7b adds draft replies and routing targets | fetch = 0, store = 1, draft reply = 3 (7b) | `docs/agents/pat.md` |
| **Casio** | Agenda | Reads iCloud Calendar, extracts meetings, finds conflicts/free slots | read = 0, store = 1, create event = 3 | `docs/agents/casio.md` (Block 11) |
| **Florentino** | Organisation | Job-application tracking, matching, company research, prep packs | read = 0, store = 1, notify = 2, status change = 3 | `docs/agents/florentino.md` (Block 9) |
| **Mourinho** | Business | Drafts LinkedIn content from the owner's activity and check-ins; never posts | read = 0, store draft = 1, notify = 2 (no posting action exists) | `docs/agents/mourinho.md` (Block 10) |
| **Rocky** | Health | Weekly training plan from Baymax's readiness and Meteo's forecast | read = 0, log session = 1, plan / plan change = 3 | `docs/agents/rocky.md` (Block 13) |
| **Lisa** | Organisation | Weekly review narrative from cross-module stats | read = 0, store review = 1, notify = 2 | `docs/agents/lisa.md` (Block 14) |

A spec listed as "(Block N)" doesn't exist yet — the row is a placeholder in the catalogue until that block ships its own `docs/agents/<agent>.md`.

## 13. Interaction map

Agents don't call each other directly — they publish events and other agents subscribe, through the agent messaging system built in Block 6 (`agent_message` table, `app/agents/core/messaging.py`; see `docs/decisions/0009-agent-messaging.md`). Nothing below is live yet — no real sender or receiver exists until Block 7. This map records the intended senders, events and receivers so each block implements its half correctly.

Pat already computes and stores the receiver of each mail (`mail_message.routed_to`, Block 7b) but publishes nothing until the receiving agent exists — the rows below stay "intended" until then.

| Sender | Event | Receiver(s) | Built in |
|---|---|---|---|
| Pat | job email / job alert detected | Florentino | Done (Block 9): `job_mail` event, sender + summary only |
| Pat | meeting request detected | Casio | Block 7 (sender), Block 11 (receiver) |
| Pat | booking / trip detected | Casio, Meteo | Block 7 (sender), Block 11 (receivers) |
| Pat | company email about an application | Florentino (status update proposal) | Done (Block 9): same `job_mail` event; Florentino matches the sender's domain to an application |
| Meteo | bad weather on day X (actionable event on the calendar) | Rocky | Block 11 (sender), Block 13 (receiver) |
| Baymax | daily readiness signal (green / amber / red) | Rocky | Block 12 (sender), Block 13 (receiver) |
| Florentino | target roles / content themes | Mourinho | Done (Block 10): `target_roles` event, sent when the owner saves Florentino's requirements |
| Centinela | playbook action taken on another agent | the affected agent (via its own run, not a message) | Block 6 |

Until Block 6 ships the messaging system, none of this runs — each row is a commitment for whichever block builds the sender, the receiver, or both.
