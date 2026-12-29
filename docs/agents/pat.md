# Agent spec — Pat

| Field | Value |
|---|---|
| **Department** | Communication |
| **Purpose** | Read the owner's new mail, classify it, write a short summary and extract dates and tasks, so the important things surface without opening the inbox |
| **Role in the platform** | First agent whose input is private, unstructured text: validates deterministic-first extraction, the local-only model path and data minimisation (ADR 0015) |

## 1. Behaviour

### Triggers
- **Schedule:** daily at **08:00, Europe/Madrid**, through the shared `POST /agents/trigger-due` sweep (ADR 0006).
- **Worker:** `POST /agents/pat/mail/ingest`, called by the local mail worker with a batch it has already analysed. Starts a normal run with `trigger="worker"`.
- **Manual:** "Run now" from the agent detail page.

### Inputs
Where mail comes from depends on the backend's `PAT_MAIL_SOURCE` (ADR 0015):

| `PAT_MAIL_SOURCE` | Scheduled / manual run | Worker-triggered run |
|---|---|---|
| `mock` (default, tests, CI) | Reads `MockMailProvider` — a deterministic synthetic mailbox, new ids each day — and analyses it in-process, without a model (`llm_status = "skipped"`) | Stores the worker's batch |
| `worker` | Maintenance only (retention purge) | Stores the worker's batch |

The real source is Gmail over IMAP, read **only** by `worker/pat_mail_worker.py` on the owner's machine (see "Running the mail worker" below). The backend never holds the Gmail credential and never sees a mail body.

The owner's **important senders** (`config.important_senders`, a list of addresses, editable from Pat's panel in the UI) are an outright override: mail from one of them is always `important` at confidence 1.0, decided before any score is computed — whatever else is in the subject or body. A mail merely claiming to be urgent, from anyone else, never gets that for free.

### Pipeline (deterministic first)
`app/agents/pat/classify.py` — standard library only, shared byte-for-byte with the worker:

1. **Important senders first.** If the sender's address is in `config.important_senders`, classify returns `important` at confidence 1.0 immediately — no scoring, no model. Otherwise:
2. **Classify** into `important · admin · promotions · jobs · scheduling · travel · other` from weighted signals: sender domain hints and bulk-sender patterns, subject keywords (×2), body keywords (capped at 2 so keyword stuffing can't win), unsubscribe lines, and a weak "personal question from a non-bulk sender" signal. Whole-word matching, English and Spanish. Ties or no signal → `other` with low confidence, never `important`.
3. **Confidence** from the winning score and its margin over the runner-up (0.4 / 0.65 / 0.85 / 0.95). The threshold is **0.8**.
4. **Extract dates** (ISO, `dd/mm[/yyyy]`, "18 de enero", "March 3rd", "mañana"/"tomorrow"), resolved against the day the mail arrived, each tagged with what it's for — **deadline · event · payment due · mentioned**, from nearby words in the same sentence (the most specific kind wins when a date is found more than once) — and a one-line label (the cleaned sentence), and **tasks** (sentences with a request marker such as "please", "could you", "necesito que"), at most 5 and 3. A marker alone isn't enough: a sentence is never a task when it's a conditional suggestion ("contact us *if* you notice…"), the sender describing its own action ("we will investigate…"), or generic advice with no concrete ask ("review your account security regularly", "report fraud to the police") — the same filter applies to the model's own tasks below, as a safety net.
5. **Summarise** deterministically: subject + first sentence, with links and addresses replaced, at most 280 characters.
6. **Local model, only below the threshold, only on the worker:** the worker sends the mail to Ollama (`OLLAMA_MODEL`, default `gemma3:4b`) with a prompt that marks the body as data inside `<email>` tags and a strict JSON schema. The answer is validated (`parse_llm_result`); anything off-contract keeps the deterministic result with `llm_status = "failed"`. Dates always come from the rules — in the eval run the model invented dates that weren't in the text.

### Steps (as logged in each run)
1. Fetch new mail (mock mailbox, or "N message(s) from the local worker", or "nothing to fetch here" in worker mode).
2. Classify and store (skipped when there's nothing to store).
3. Propose draft replies (only when a stored mail came with a draft).
4. Purge old mail (also gives up on approved drafts the worker hasn't written within 7 days).

### Draft replies (Block 7b)
- **Who gets one:** mail classified `important` or `scheduling`, from a non-bulk sender, that asks something (a question or an extracted task). Bulk senders never do, whatever the body says.
- **Who writes it:** the local worker — the local model with a prompt that marks the mail as data, forbids committing to anything on the owner's behalf and asks for `[placeholders]` where a decision is needed; links are stripped from the result. If the model fails, a fixed acknowledgement template (English or Spanish). The mock path uses the template.
- **Lifecycle and where the text lives:**
  1. *pending* — the text exists only in the approval's payload (editable in the inbox; the payload summary, which reaches notifications, only names the recipient and category).
  2. *approved* — the executor copies it to `mail_message.draft_body`, the worker's outbox, and the approval's copies are replaced with a placeholder. In mock mode the mock provider "saves" it at once (*saved*).
  3. The worker (`GET /agents/pat/drafts/approved`) finds the original in Gmail by its exact Message-ID (IMAP header search is a substring match, so the fetched id is compared again; ids that aren't plain printable ASCII are never searched), skips it if Drafts already holds a reply to it (so a retried cycle never writes it twice), writes the reply with `IMAP APPEND` into the `\Drafts` folder (`\Draft` flag; never sent) and reports `POST /drafts/{id}/outcome` → *saved*, or *failed* if the original is gone. The text is wiped either way.
  4. *rejected* / *expired* / *failed* — the text is wiped from the approval at once (a core resolution hook, see ADR 0008's consequences).
- Dry-run proposes no drafts: nothing was stored to reply to. Neither does any `draft_reply` level other than 3 — the text must never be stored outside a pending approval.
- One failing draft (a hostile Message-ID or subject) is reported as failed and the worker moves on; it never stops the cycle.

### Routing (as data only)
`routed_to` is computed on the backend from the validated category — `jobs → florentino`, `scheduling → casio`, `travel → casio`, everything else none — and stored with the mail. Since Block 9, mail routed to **Florentino** is also published to it as a `job_mail` agent message (ADR 0009) with only what Pat already stores — sender, cleaned summary, message id and date, never a body — so Florentino can propose application status updates. Nothing is published to Casio yet (Block 11), and Meteo is left out on purpose (trip detection is Meteo v2). The UI never implies delivery to an agent that doesn't exist: it checks `routed_to` against the agents overview and shows **"For Florentino"** when the agent is built, or **"Held for Casio (not built yet)"** when it isn't — the same rule for any future agent, not Casio-specific. The Inbox hero's own count follows suit ("N held for Casio (not built yet)", never "N to Casio").

### Inbox actions
Every task or date Pat extracts is either actionable or shown as plain text — never a button that does nothing:
- **A task**, or a date whose kind is **deadline, event or payment due** (never a bare "mentioned" date, and never a past one) gets **"Add to Plan"**: a confirm step with an editable, pre-filled title (the task text, or the date's one-line label) and date, then `POST /agents/pat/mail/{id}/items/{tasks|dates}/{index}` with `{"action": "add_to_plan", "title", "due_date"}` — creating a real `Task` through the normal `crud.create_task` path and marking the item `added` with the new task's id.
- Every item also gets **"Dismiss"** (same endpoint, `{"action": "dismiss"}`), no confirm step.
- Either action is final: an already-`added` or already-`dismissed` item answers 409 to a repeat call. Both are stored inside the mail's own `extracted` JSON (`status: "pending" | "added" | "dismissed"`, `task_id`) — no new table, and rows stored before this shipped keep their old bare-string items until acted on (read back as `status: "pending"`).
- A date in the past is shown as past, never offered as an action.

### Actions and autonomy
| Action | Level |
|---|---|
| `fetch_new_mail` | 0 — inform only |
| `store_mail` | 1 — act silently (dry-run simulates it) |
| `draft_reply` | 3 — needs approval (each draft, every time) |
| Anything else | 4 — forbidden |

There is **no send action** at all, not even a denied one. Deduplication is by `provider_message_id`, so re-runs and repeated worker batches never duplicate a row.

### Notifications
Each draft opens an approval, which notifies through the bell (and Telegram, title only — the agent's data is private). Nothing else.

### Data and retention
- Sensitivity: **private**. Neon stores only `mail_message`: sender address, subject, received time, category, confidence, summary (≤280), extracted dates/tasks, `llm_status`, message-id. No body, recipients or attachments. Subject is cleaned the same way as the summary (links, addresses and long numbers replaced) before it leaves the machine. The ingest schema forbids extra fields, so a worker bug that started sending a body fails with 422 instead of being silently dropped.
- **Retention:** `config.retention_days` (default **30**; an invalid value falls back to 30, never to "keep forever"). The "Purge old mail" step runs on **every** run, including dry-run and worker-mode maintenance runs — deleting expired private data is a platform guarantee, not an agent decision, so it is deliberately not gated by the rules engine.
- New agents start in **dry-run**: the owner reviews the "Store N new message(s): …" breakdown in the run history before switching Pat to live.

### Limits and failure handling
- Ingest batches are capped at 200 messages; the worker sends 50 at a time.
- A busy or paused Pat answers the worker with 409 / 423; the worker leaves the rest for its next cycle.
- IMAP and model errors on the worker are reported by type only — never a body, subject or credential.

## 2. Display in Nexo

- **Agent detail page (`/agents/pat`):** the "Classified mail" list (ui-guidelines "Mail list") above the run history: category filter, one row per message with category badge, review badge where relevant, routing badge, and each date/task either actionable ("Add to Plan" / "Dismiss") or plain text.
- **Inbox (`/inbox`):** the hero, mail list and mail preview share the same rules — routing never implies delivery to an agent that doesn't exist, and every extracted item is actionable or plain text.
- A message that looks like it should have a drafted reply (category `important`/`scheduling`, non-bulk sender) but has none shows **"Draft pending: waiting for your local worker"** — a conservative hint computed from already-public fields only (the body is never stored, so this can never be certain), covering the case where Pat's `draft_reply` autonomy isn't at the approval level yet.
- **Agents overview:** under Communication (violet).

## 3. Evals

28 synthetic cases in `app/agents/pat/eval_cases.py` (seeded into `eval_case` from code at startup): every category, 4 deliberately ambiguous cases, 3 prompt-injection cases, 1 case checking that an important sender overrides a competing signal, and 1 data-breach notice whose only "asks" are a conditional suggestion, generic advice and the sender's own action — none of which should ever surface as a task (grading compares `category` and `classify.date_values(dates)` only — a case's `expected` never needs a date's kind or label, so every existing case kept its original `expected` unchanged when dates grew a kind and label). Run the deterministic suite (shows on `/agents/stats`):

```bash
cd backend && uv run python -m app.agents.core.run_evals pat
```

Compare local models on the same cases (synthetic data only, nothing leaves the machine) — accuracy and, for cases that actually reach the model, its average latency:

```bash
uv run worker/pat_mail_worker.py --eval gemma3:4b
uv run worker/pat_mail_worker.py --eval qwen2.5:7b
```

Results on 2026-12-23 (CPU, Ollama): deterministic 24/26 (92%); deterministic + `gemma3:4b` 24/26; deterministic + `qwen2.5:7b` 24/26. Each model solved two of the four ambiguous cases (different ones) and all injection cases passed. `gemma3:4b` stays the default: same accuracy, smaller and faster (latency measurement was added after this run; the next run against a real Ollama prints both models' figures).

Before/after the extraction-quality changes above (2026-12-26, deterministic suite only — classification accuracy is orthogonal to the task-filtering and date-kind work, so the two still-ambiguous cases are unaffected either way): **before** (same 27 cases, pre-dating this change) 25/27 (93%); **after** (28 cases, the new breach-notice case included) 26/28 (93%) — unchanged accuracy, one more case, zero regressions.

## 4. Running the mail worker

On the owner's machine, with Ollama running and the model pulled (`ollama pull gemma3:4b`). The worker needs these variables **in its own environment only** — never on the command line (shell history), never `backend/.env`, never Render. Keep them in a private env file instead, e.g. `~/.config/nexo/worker.env` (`chmod 600`), and run the worker with `uv run --env-file ~/.config/nexo/worker.env worker/pat_mail_worker.py` (see `docs/activation-checklist.md` (e)):

| Variable | Required | Meaning |
|---|---|---|
| `NEXO_BACKEND_URL` | yes | e.g. `https://<your-backend>.onrender.com` |
| `AGENT_WORKER_TOKEN` | yes | same value as the backend's `AGENT_WORKER_TOKEN` |
| `GMAIL_IMAP_USER` | yes | the Gmail address |
| `GMAIL_IMAP_APP_PASSWORD` | yes | a Google **app password** (needs 2-Step Verification) |
| `GMAIL_IMAP_HOST` | no | default `imap.gmail.com` |
| `OLLAMA_MODEL` | no | default `gemma3:4b` |
| `OLLAMA_TIMEOUT_SECONDS` | no | default 120 — on a CPU-only machine, where a single inference can take minutes, set this to 300 or higher |
| `OLLAMA_KEEP_ALIVE` | no | default `30m` — how long Ollama keeps the model loaded between cycles, so it isn't reloaded from disk every time |
| `PAT_LOOKBACK_DAYS` / `PAT_FETCH_LIMIT` / `PAT_POLL_MINUTES` | no | 2 / 50 / 30 |

Each cycle reads new mail, then writes any drafts the owner has approved. The model is warmed up once at startup (an empty-prompt request) so the first real message doesn't pay its load time against its own timeout. In `--loop` mode, a cycle that fails on a network error (IMAP or the backend — e.g. Render's free tier waking from its own cold start) never crashes the worker: it backs off before the next cycle (15s, doubling up to the normal `PAT_POLL_MINUTES` interval) instead of waiting the full interval, and resets once a cycle succeeds. A one-shot run (no `--loop`, meant for cron/launchd) still exits non-zero on a failure — the next scheduled run is the retry.

```bash
uv run --env-file ~/.config/nexo/worker.env worker/pat_mail_worker.py          # one cycle
uv run --env-file ~/.config/nexo/worker.env worker/pat_mail_worker.py --loop   # keep polling
```

On the backend set `PAT_MAIL_SOURCE=worker` so the scheduled run stops reading the mock mailbox. Revoking the app password in the Google account cuts the worker off immediately.

## 5. Acceptance criteria

- In dry-run, a run reads the mailbox and logs what it would store, and stores nothing.
- In live mode, a run stores only the reduced fields; a second run the same day stores nothing new.
- Mail older than the retention window is deleted on every run, whatever the mode.
- A body that tells the model or the rules to reclassify it, reply or forward never changes the category and never creates an action.
- The worker's ingest is rejected without the worker token, with a user token, with an unknown category, a long summary or any extra field.
- Approving a draft from the inbox saves it (mock) or hands it to the worker exactly once; rejecting saves nothing; in every outcome the draft text disappears from the approval.
- No test touches a real IMAP server, Ollama or the network.

## 6. Future improvements

- Publish routing events once Florentino (Block 9) and Casio (Block 11) exist.
- Run the worker unattended (login item / systemd user unit).
- An eval "Run" button in the UI instead of the CLI.
