# ADR 0005 — Telegram as a second notification channel (send-only)

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Notifications currently only exist in-app: a `Notification` row the header
bell reads (`docs/agents/architecture.md` §9). The roadmap ("Later" in
`README.md`) names a Telegram bot as the conversational entry point for
notifications, approvals and commands to the agents — a bot the owner
talks to. That full scope needs an `Approval` table (level 3, not built —
every level-3 action is still denied, see `app/agents/core/rules.py`) and
an inbound webhook or polling loop to receive commands. None of that
exists yet, and building it now would be speculative: there's nothing to
approve (no agent proposes a level-3 action) and no command to run yet.

What *is* useful today: Meteo runs unattended every morning and Centinela
(once live) would only ever notify about a problem — the owner won't see
either unless they happen to open Nexo. A push to a phone they already
carry is worth having now, independent of the conversational features.

## Decision

Scope this block to **outbound delivery only**: Telegram echoes a
notification that already exists, it never originates one. No inbound
handling (no webhook, no polling, no bot commands) — that's deferred to
whichever later block actually needs approvals or commands, as a later
roadmap step.

- **Bot, not a webhook or a polling loop.** A single Telegram bot
  (created once by the owner via @BotFather, outside the repo — see
  `development.md`) sends messages via a plain `POST
  https://api.telegram.org/bot<token>/sendMessage` call. No inbound
  endpoint is needed for a send-only channel, so there's no webhook to
  expose publicly and nothing to run continuously in local dev.
- **Owner-only, single chat.** `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
  are both optional settings (`app/core/config.py`). Unset means the
  feature is simply off — notifications keep working in-app exactly as
  before. This is a personal dashboard with one user; there is no chat
  registry or multi-user routing to build.
- **Telegram is an echo of the in-app notification, not a separate
  record.** `Notification.channel` keeps its existing single value
  (`in_app`) and no schema change is needed: the `agent_run_step`-sized
  question "did Telegram delivery succeed" isn't worth its own column yet,
  since there's nothing downstream that reads it (no retry queue, no
  per-channel read state). `app/agents/core/notifications.deliver()` is
  called once a notification's `sent_at` is set (i.e. it would already
  show as delivered in-app) and best-effort echoes the same title/body to
  Telegram.
- **Best-effort, never fails the run.** `send_telegram_message()` catches
  every `httpx` error and logs a warning; a Telegram outage, a revoked
  token, or no configuration at all must never turn an agent run itself
  into a failure. The in-app notification is always the source of truth.
- **No real network calls in tests.** Same rule as every other external
  integration in this project (Meteo's Open-Meteo client) — tests patch
  `send_telegram_message` and assert it was (or wasn't) called with the
  right text, never hit the real Telegram API.

## Consequences

- **Positive:** zero cost, no new infrastructure (no webhook endpoint, no
  background poller), works identically whether the backend is asleep or
  awake (it's push, triggered by the same code path that already creates
  the in-app notification), and is fully optional — nothing breaks for an
  owner who hasn't set up a bot.
- **Negative:** no delivery confirmation or retry if the Telegram API call
  fails — acceptable for a personal "nice to have" push, not for anything
  safety-critical; the in-app bell remains authoritative.
- **Deferred:** approvals (level 3) and bot commands both need inbound
  handling and are explicitly out of scope here — the roadmap
  already tracks them as a later, separate step.

## Update — 2026-12-23: sensitivity-aware external delivery

The echo used to send every notification's title and body to Telegram. That
is fine for Meteo or Centinela, but not for agents that handle personal data
(Baymax's health data now, Pat's mail next): an approval's summary would
carry it to a third party, against the project's sensitivity rule
(`docs/agents/architecture.md` §5).

Every `Notification` now records a `sensitivity` (`public` / `private`,
default `private`). Producers take it from the action type's own declaration
(`register_action_executor(..., sensitivity=...)`) or, failing that, the
agent's (`register_agent(slug, data_sensitivity=...)`), defaulting to
private. The rule lives in one place, `notifications.external_text`: the
in-app bell always shows the full body; an external channel gets the full
body only for a public notification, otherwise just the title (kept generic
by producers, e.g. "Pat needs your approval") and "Open Nexo to see the
details." Meteo and Centinela are public; Baymax is private.

A failed send is now logged without a traceback: httpx errors embed the
request URL, which contains the bot token.
