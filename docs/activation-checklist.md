# Activation checklist: turning on real integrations

Nexo runs today on mocked/synthetic data for every integration except the
Apple Health Shortcut. This is the order to turn the real ones on, each
step naming where its value goes, how to check it worked, and how to
undo it. **No step asks you to paste a secret into this chat or into the
repository — only into Render's dashboard, GitHub's repo settings, or
your own machine's environment.**

Where things live:
- **Render** — the backend's environment variables (Render dashboard → the
  `nexo` service → *Environment*). Restart the service for a change to
  take effect (Render does this automatically on save).
- **GitHub** — repo *Settings → Secrets and variables → Actions*: secrets
  for tokens, variables (`vars.*`) for non-secret values like
  `BACKEND_URL`. Used only by `.github/workflows/trigger-due.yml`.
- **Worker local env** — a private env file on your own machine, never
  the shell command line (it ends up in shell history):
  `~/.config/nexo/worker.env`, `chmod 600`. Run a worker with
  `uv run --env-file ~/.config/nexo/worker.env worker/<script>.py`.
  Holds `NEXO_BACKEND_URL`, `AGENT_WORKER_TOKEN`, and — only once Pat's
  worker is running too — `GMAIL_IMAP_USER`/`GMAIL_IMAP_APP_PASSWORD`.
  Never set on Render, never in the repo.

## (a) Neon backup with a tested restore

**Where:** nothing to set — this is a Neon console exercise, not a config
value.

1. In the Neon console, open the project's **Branches** view. Neon keeps
   a rolling history of the database automatically; check the *history
   retention* window shown there for your plan (it has changed over
   time, so read the current value rather than assume a number).
2. Create a branch from a point in time a few minutes in the past (Neon
   calls this "restore" or "branch from a timestamp" depending on the
   console version).
3. Connect to that branch's own connection string (Neon gives you a
   separate one per branch — never reuse the production `DATABASE_URL`
   for this) and run a read-only query (e.g. `select count(*) from
   "user";`) to confirm the data is really there and matches what you
   expect from that point in time.
4. Delete the test branch once you've confirmed it restores cleanly —
   branches count toward the project's storage.

**Verify:** the test branch's row counts/content look right for that
timestamp.
**Undo:** delete the branch (step 4). Nothing on the production branch
is touched by creating or deleting a restore branch.

## (b) No-secret config: GitHub activity, Greenhouse/Lever boards

These are not secrets — public identifiers, safe in Render's environment
tab but never useful to anyone without the rest of Nexo.

**Where:** Render → Environment, on the backend service.

1. `GITHUB_ACTIVITY_USERNAME=<your-github-username>` — Mourinho's content
   plan starts reading your public GitHub activity (commits, PRs) instead
   of the mocked provider (`app/agents/core/github_activity.py`).
2. `FLORENTINO_GREENHOUSE_BOARDS=<slug1,slug2>` and/or
   `FLORENTINO_LEVER_COMPANIES=<slug1,slug2>` — Florentino starts pulling
   real postings from those companies' public Greenhouse/Lever job
   boards, no API key needed. Find a company's slug from its own careers
   page URL (e.g. `boards.greenhouse.io/<slug>` or
   `jobs.lever.co/<slug>`).

**Verify:**
- GitHub: trigger Mourinho's run (**Agents → Mourinho**, "Run now") and
  check its content plan cites a real recent activity item instead of the
  mocked one.
- Florentino: trigger its scheduled collection and check **Agents →
  Florentino → Offers** for postings from the boards you named, instead
  of only the GDELT-backed/mock ones.

**Undo:** clear the variable (empty string, same as `.env.example`'s
default) and restart. Both providers fall back to their mock/off
behaviour immediately — nothing to clean up in the database, since
collected offers are just rows you can leave or delete from
**Agents → Florentino → Offers → Discard**.

## (c) Gemini API key (free tier, never enable billing)

**Where:** Render → Environment, on the backend service:
`GEMINI_API_KEY=<your key>`.

1. Create the key in Google AI Studio (not Google Cloud Console's paid
   Vertex AI path) — AI Studio's free tier needs no credit card.
   **Do not link a billing account at any point**; a key with billing
   enabled stops being free the moment usage crosses the free quota.
2. Paste it only into Render's environment tab.

This key is only ever used for **public**-sensitivity calls (job-offer
matching text, company news classification) — never mail, health data or
your CV (`docs/agents/architecture.md` §5, ADR 0010). If it's unset,
those calls degrade gracefully to scoring from raw text alone
(`app/agents/florentino/extraction.py`'s own docstring) — nothing breaks
either way.

**Verify:** trigger Florentino's run and check an offer's match reasoning
mentions matched/missing requirements beyond plain keyword overlap — that
means the hosted call ran. Google AI Studio's own dashboard also shows
recent request counts for the key.

**Undo:** remove `GEMINI_API_KEY` on Render and restart. Every
hosted-provider call path already treats "the key is missing/invalid" as
"skip the enrichment," never as an error — confirmed by the existing
fallback behaviour above.

## (d) Local Ollama worker running

**Where:** `~/.config/nexo/worker.env` on your own machine (see "Where
things live" above). `AGENT_WORKER_TOKEN` already exists on Render — the
backend now refuses to start in production without it, ≥32 chars and not
`changethis` (`app/core/config.py`'s
`_agent_tokens_are_set_outside_development`) — so there is nothing new to
generate here, only to copy.

1. Use the same `AGENT_WORKER_TOKEN` already set on Render. If you
   genuinely don't have it to hand, read it from Render's own
   environment tab — don't generate a second one, since the worker and
   the backend must agree on the same value.
2. Install Ollama locally and pull a model, e.g. `ollama pull gemma3:4b`.
3. Create `~/.config/nexo/worker.env` (`chmod 600 ~/.config/nexo/worker.env`)
   with:
   ```
   NEXO_BACKEND_URL=https://<your-render-url>
   AGENT_WORKER_TOKEN=<the value from Render>
   ```
   On a CPU-only machine, where a single inference can take minutes, also
   add `OLLAMA_TIMEOUT_SECONDS=300` (default 120) — it must stay below
   the backend's claim lease, which the worker checks at startup. Then
   run:
   ```
   uv run --env-file ~/.config/nexo/worker.env worker/ollama_worker.py
   ```
   (`docs/decisions/0011-local-worker.md`). Leave it running in a
   terminal — there's no background-service wiring yet. A dropped
   connection to the backend (Wi-Fi blip, or Render's free tier waking
   from its own cold start) never crashes it: it backs off and keeps
   polling.

**Verify:** the terminal logs a claim/complete cycle once Florentino or
Mourinho queues a private job (cover letter, LinkedIn draft rewrite).
Centinela's own run output (**Agents → Centinela**, `local_worker` in its
report) should show `"offline": false` once the worker has picked up at
least one job.

**Undo:** stop the worker process (Ctrl-C). Nothing degrades beyond what
already happens today: private jobs simply stay `pending` (their
deterministic template keeps showing) until Centinela's threshold
(`LOCAL_WORKER_OFFLINE_HOURS`, default 18h) flags it as offline and the
cover-letter screen shows "Waiting for your local worker since HH:MM"
instead of "Drafting…". The same threshold also covers Pat's approved
drafts waiting to be written to Gmail (step (e)) — either kind of
backlog, past 18h, counts as "offline".

## (e) Pat with the Gmail app password

**Where:** Render (one flag) + your own machine's environment (the
credential itself). See `docs/decisions/0015-pat-gmail-imap-local-worker.md`
for the full design and its accepted risk (a Gmail app password is
whole-account access, not scope-limited), and `docs/agents/pat.md` §4
"Running the mail worker" for the day-to-day mechanics.

1. Turn on 2-Step Verification on the Gmail account, then create an **App
   password** (Google Account → Security → App passwords).
2. On Render: set `PAT_MAIL_SOURCE=worker` (was `mock`) — this switches
   Pat's scheduled run to maintenance-only; real mail now arrives through
   the worker instead.
3. Add to the same `~/.config/nexo/worker.env` from step (d) (it already
   has `NEXO_BACKEND_URL` and `AGENT_WORKER_TOKEN`):
   ```
   GMAIL_IMAP_USER=<your gmail address>
   GMAIL_IMAP_APP_PASSWORD=<the app password>
   ```
   Then run:
   ```
   uv run --env-file ~/.config/nexo/worker.env worker/pat_mail_worker.py --loop
   ```

**Verify:** real subjects/categories (never bodies) appear in **Inbox**.
The worker's own terminal logs each message it reads.

**Undo:**
- Stop the worker process.
- Set `PAT_MAIL_SOURCE` back to `mock` on Render to go back to the
  synthetic mailbox.
- Revoke the app password from the Google Account's Security page — this
  cuts access immediately regardless of anything else (the ADR's own
  "accepted risk" compensating control).

## (f) Apple Health Shortcut

Already fully documented — follow
`docs/integrations/apple-health-shortcut.md` directly, it already covers
where the token goes, the exact request shape, building the Shortcut and
verifying it. One-line summary: set `HEALTH_INGEST_TOKEN` (≥32 chars) on
Render, build the Shortcut with that token in its `X-Health-Token`
header, run it once by hand and confirm a `health_sample` row lands
(doc §4). Undo: clear `HEALTH_INGEST_TOKEN` on Render — ingestion is off
whenever it's unset, and nothing currently reads `health_sample` yet
besides the Health section's own display (Baymax v2, Block 12, is what
will consume it for real).
