# ADR 0015 — Pat reads Gmail over IMAP from the local worker, with an app password

- **Status:** Accepted
- **Date:** 2026-12-23

## Context

Pat (Block 7, `docs/agents/pat.md`) reads the owner's Gmail, classifies and summarises it, extracts dates and tasks, and drafts replies. Mail is private data (architecture.md §5): it may only reach a local model, never a hosted one (ADR 0010).

Two ways to read Gmail for free:

- **Gmail API + OAuth.** Scope-limited (`gmail.readonly`, `gmail.compose`), which is the least-privilege option. But a personal OAuth app left in "testing" mode has its refresh tokens expire every 7 days, and leaving testing mode with a restricted Gmail scope requires Google's verification (a security assessment that is not free). A token that dies weekly means an agent that silently stops working weekly.
- **IMAP + an app password.** Doesn't expire that way; needs only 2-Step Verification on the account. But an app password grants access to the **whole account**, not a scope.

There is a second constraint the API choice doesn't solve: where the mail body goes. The backend runs on Render and stores data in Neon. Anything the backend reads — or puts into an `LlmJob` prompt for the local worker (ADR 0011) — passes through and is stored by third parties.

## Decision

**IMAP with an app password, used only by the local worker on the owner's machine.**

- `worker/pat_mail_worker.py` runs on the owner's PC next to Ollama. It connects to Gmail over IMAP (TLS), reads new messages, classifies/extracts them with the same deterministic rules the backend uses, sends only low-confidence messages to the local model (`OLLAMA_MODEL`, default `gemma3:4b`; `qwen2.5:7b` is the comparison candidate in the evals), and posts the **reduced** result to the backend.
- The app password lives **only in the worker's local environment** (`GMAIL_IMAP_USER`, `GMAIL_IMAP_APP_PASSWORD`). It is never set on Render, never in the repo, `.env.example`, tests or fixtures.
- **Full bodies never leave the machine.** They exist in the worker's memory for the duration of one message and are not written to disk, logged, or sent anywhere. Pat therefore does **not** use the `LlmJob` queue for mail: a queued prompt would carry the body through Render into Neon.
- **What Neon stores** (`mail_message`): sender address, subject, category, confidence, extracted dates/tasks, a short summary (≤280 chars) and the provider message-id (to deduplicate) — no body, no attachments, no recipients. Subject and summary are cleaned before they leave the machine and again on the backend — links, e-mail addresses and long numbers (one-time codes, card and account numbers) are replaced — and both are length-capped. A sender header with no parsable address is stored as `unknown`, never as the raw display name. Retention is **30 days** by default, configurable through Pat's `config.retention_days`, enforced by a "Purge old mail" step in Pat's scheduled daily run; subject ages out with the rest of the row, not on its own.
- **Reading is read-only:** `INBOX` is opened with `EXAMINE` (read-only select) and messages are fetched with `BODY.PEEK[]`, so reading never marks mail as seen.
- **Drafts (Block 7b):** the worker generates the draft text locally; the approvals inbox holds that text **only while the approval is pending** (and, once approved, until the worker has written it). The worker writes approved drafts to Gmail with `IMAP APPEND` into whichever folder carries the `SPECIAL-USE \Drafts` attribute — never located by name, since Gmail localises folder names. Pat never sends mail; there is no send action at all, not even a denied one. Once a draft is resolved (saved, rejected or expired), its text is wiped from the database.
- **How a worker result enters a run.** The worker posts to `POST /agents/pat/mail/ingest` with its own `X-Worker-Token` (same token as ADR 0011). The endpoint starts a normal Pat run (`trigger="worker"`) and the run stores the batch through the rules engine, so dry-run, autonomy levels, step logging and the run history apply exactly as for a scheduled run.
- **Mock by default.** The backend's `PAT_MAIL_SOURCE` is `mock` unless set to `worker`. In mock mode the scheduled run reads a deterministic synthetic mailbox (`MockMailProvider`) and runs the deterministic pipeline in-process (synthetic data only, no model call). In `worker` mode the scheduled run only does maintenance (retention purge, expiring stale drafts); mail arrives through the worker.

### Abuse limits

The worker token (`AGENT_WORKER_TOKEN`, at least 32 random bytes — e.g. `openssl rand -hex 32`) is the only thing standing between the ingest endpoint and fake mail in the owner's list. So ingest also refuses (429) once more than 1,000 messages would be stored in a rolling 24 hours, batches are capped at 200, every field is length-bound, unknown fields are rejected, and a sender-controlled `Date` in the future is clamped to now so it can't dodge retention.

### Accepted risk

An app password is not scope-limited: whoever holds it can read and send as the owner. This is a known trade-off, accepted because the OAuth alternative either breaks weekly or costs money. Compensating controls: the credential exists on one machine only (the owner's PC, never on a server); the worker's code only issues `EXAMINE`, `FETCH BODY.PEEK[]`, `LIST` and `APPEND`; revoking the app password from the Google account cuts access immediately and independently of anything else.

## Consequences

- **Positive:** no expiring tokens, no verification process, zero cost. Mail bodies never reach Render, Neon or any hosted model.
- **Positive:** the same deterministic classifier runs on both sides. It is a dependency-free module (`app/agents/pat/classify.py`, standard library only) that the worker loads by file path, so the worker still doesn't import the backend package (ADR 0011) and the two can't drift apart.
- **Negative:** Pat only sees new mail while the worker runs on the owner's machine. Until that is automated (a login item/systemd unit, still not built), "Pat is live" means "the worker has been started".
- **Negative:** whole-account credential, see "Accepted risk".
- **Not done in this block:** no real account is connected by default. Everything above is implemented behind the provider interface and only activates once the owner sets the worker's environment variables.

## Amendment (2026-12-23)

The owner decided the subject line isn't sensitive enough to exclude, as this ADR anticipated above. `mail_message.subject` is now stored (same cleaning, same retention, nullable only for rows ingested before the column existed). Nothing else in this decision changes.
