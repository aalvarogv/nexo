# ADR 0008 — Approvals (level 3): real decisions, not a stub

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Level 3 ("ask first") has existed in the rules engine's design since Block 1, but `propose_action` has always treated it exactly like level 4 (forbidden): denied outright, fail-safe, because there was no `Approval` table to hold a pending decision. `docs/agents/architecture.md` §8 already sketched the table's shape (`id, proposed_action_id, status, requested_at, resolved_at, expires_at`); this block builds it for real. Centinela v2 (same block) needs a genuine level-3 action — proposing to re-enable an agent its own circuit breaker paused — so approvals get proven end-to-end rather than shipped as dead code with nothing using it yet.

## Decision

### The real side effect can't live in the handler's closure

Every other autonomy level executes inline: the handler calls `propose_action`, gets a `ProposedActionGate`, and immediately calls `gate.execute(fn)` — `fn` is a closure capturing whatever the handler needs. That closure only exists for the lifetime of the request that proposed the action. An approval can be decided hours or days later, in a different request, so there's nothing to call `fn` on by then.

Two things change to make a deferred execution possible:

1. **`ProposedAction` gains a structured `payload: dict | None` field**, alongside the existing `payload_summary` string. `payload_summary` stays what a human reads in the inbox; `payload` is what code acts on. This is also why "edit" (part of this block's own requirement) makes sense at all — editing a string summary wouldn't change anything real, editing structured data would.
2. **A new action-executor registry** (`app.agents.core.executors`, same shape as `app.agents.core.registry`'s agent-handler registry): `action_type -> Callable[[Session, Agent, AgentRun, ProposedAction], None]`. When an approval is approved, the approvals-decision endpoint looks up the executor for that action type and calls it with the (possibly edited) `payload` — never the original handler's closure.

A level-3 action's handler still calls `gate.execute(fn)` for consistency with every other level (so "the gate is always the single place that could run something" stays true in code), but `fn` is irrelevant for level 3: `should_execute` is `False`, same as it always has been, so `fn` never runs. The entire real effect lives in the registered executor instead.

### Expiry: deny on expiry, checked lazily

`architecture.md` §4 already specifies "default: deny on expiry." A pending approval gets a fixed `expires_at` (`DEFAULT_APPROVAL_EXPIRY_HOURS = 24`, not yet per-agent configurable — nothing has needed a different window yet) at creation time. Expiring overdue approvals doesn't get its own scheduled job: `expire_pending_approvals(session, now)` runs both when the approvals inbox is read (`GET /agents/approvals`) and as one extra step inside the existing hourly `POST /agents/trigger-due` sweep (ADR 0006) — an expired approval will be caught within an hour even if nobody opens the inbox, and instantly if they do.

### Audit trail: no separate log table

`Approval` (`status`, `requested_at`, `resolved_at`, `expires_at`) plus `ProposedAction` (`decision`, `executed_at`, `created_at`, and now `payload`) together already answer every audit question that matters: what was proposed, when, what was decided, when, and what (if anything) actually executed. A third, separate audit-log table would just restate the same facts a second time — skipped.

### `ProposedAction.decision` grows three new values

`pending_approval` (level 3, just proposed) resolves to exactly one of `approved`, `rejected` or `expired`. `app.agents.core.stats.build_agent_stats` is updated accordingly: `approved` counts as executed (same bucket as `executed`), `rejected`/`expired` count as denied (same bucket as `denied`) — `pending_approval` counts as neither, since it hasn't been decided yet.

### API

- `GET /agents/approvals?status=pending` (default `pending`) — list, joined with enough of the proposed action/run/agent to render an inbox row without a second request.
- `POST /agents/approvals/{id}/decision` — body `{"decision": "approved" | "rejected", "edited_payload": {...} | null}`. If the executor raises, nothing is committed — the approval stays `pending`, so a failed execution never looks like a successful one in the audit trail.

## Consequences

- **Positive:** approvals are real, end-to-end (Centinela v2's "re-enable a paused agent" proves it), with no separate audit table and no new scheduled job for expiry.
- **Positive:** the executor registry is reusable by every later block — Pat's draft-reply approval (Block 7), Casio's create-event approval (Block 8), Florentino's status-change approval (Block 9), Mourinho's draft approval (Block 10) and Rocky's plan-change approval (Block 12) all register an executor the same way, instead of each inventing its own deferred-execution mechanism.
- **Negative:** every level-3 action type now needs *two* things registered (the handler's `propose_action` call, and a separate executor) instead of one inline closure — a small but real extra step a future agent spec must remember.
- **Known gap:** `DEFAULT_APPROVAL_EXPIRY_HOURS` is a single global constant. If a later agent genuinely needs a different window (e.g. a same-day meeting proposal that must be decided within the hour), this will need to become per-action-type or per-agent configuration — not needed yet, so not built yet.

## Update — 2026-12-23: safe editing, decision-time expiry, announcements

Building the inbox UI (and its security review) exposed several gaps in the original decision:

- **Edits were unvalidated and overwrote the original.** `edited_payload` replaced `ProposedAction.payload` with any JSON, so an executor could receive a shape it was never written for, and what the agent proposed was lost. Now an action type may register a Pydantic `payload_model` alongside its executor (`register_action_executor(action_type, payload_model=...)`). An edit is validated and normalised against it (422 with field errors otherwise); an action type without one can be approved or rejected but not edited. Its JSON Schema is exposed as `ApprovalPublic.payload_schema` and drives the inbox's edit form.
- **The audit trail is extended, still without a separate table.** `Approval.original_payload` (snapshot at creation; backfilled only for approvals still pending at migration time — for already-decided ones the original is unknown and left NULL) and `Approval.edited_payload` (null if untouched) sit next to `ProposedAction.payload` (what actually executed). This reverses the "no third copy" reasoning above for payloads only: once edits exist, "what was proposed" and "what ran" are no longer the same fact.
- **Validated shape isn't enough: some fields must not change.** A payload model may mark fields read-only (`json_schema_extra={"readOnly": True}`), e.g. the agent an action targets. An edit that changes one is refused (422); the form shows them disabled. Otherwise approving a re-enable could redirect it to any agent.
- **A decision is now one transaction.** `decide_approval` claims the approval with `UPDATE approval SET status=… WHERE id=… AND status='pending' AND expires_at > now RETURNING id`. The row stays locked until commit, so a concurrent decision waits and then finds it no longer pending (409): exactly one wins and an executor never runs twice. The executor then runs inside a SAVEPOINT, with commits refused while it runs (a `before_commit` session listener raises `ExecutorCommitError`, so "executors must not commit" — `_execute_reenable` used to — is enforced, not just documented), and the effect and final status commit together. If the executor raises, only its savepoint is rolled back and the approval is recorded as **`failed`** (new status) in the same transaction, the row lock still held, so no other decision can land in between; it never ends as "approved". The stored and returned reason is sanitised (`app/agents/core/errors.py`): an `ActionPreconditionError` keeps its message, written for the owner; anything else is reduced to its type plus "see server logs", with the full error logged server-side only, since a raw message can carry SQL parameters or personal data. Level-1/2 failures in the rules engine follow the same rule. Executors re-check their own preconditions at execution time (Centinela's: the target still exists and is still paused by Centinela).
- **Expiry only held if a sweep had run.** The claim's `expires_at > now` condition enforces it at execution time: a late decision marks the approval expired and is refused with 409. The lazy sweep stays, for the inbox and stats. The API also returns `seconds_remaining`, computed on the server, so the inbox counts down from the server's clock rather than the device's.
- **Nothing announced a new approval.** `create_approval()` is now the only place an `Approval` is created, and it always adds an in-app notification with `approval_id` set (following the agent's notification policy and Telegram echo), so the bell can link straight to it. What reaches Telegram follows the general sensitivity rule in ADR 0005's update.

- **Resolution hooks (added 2026-12-23, Block 7b).** An action type may register a resolution hook (`register_resolution_hook` in `app/agents/core/executors.py`), called in the same transaction whenever one of its approvals reaches a final status — approved (after the executor), rejected, expired or failed — and, like executors, never committing. Pat uses it to replace the draft text in the approval's original/edited payload and the proposed action's payload: the audit trail keeps who decided what and when, but private text only lives in the inbox while the decision is pending (ADR 0015).
