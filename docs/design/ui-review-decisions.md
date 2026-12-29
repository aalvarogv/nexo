# UI review — redesign decisions

This records the decisions from the December 2026 UI review, which refines
the 2026-12-24 redesign (`docs/design/ui-guidelines.md`) section by section
instead of changing its foundations. Where this document and the guidelines
disagree after this round, the guidelines (amended alongside this file) win;
this document is the rationale, not a second source of truth.

Each section below ships as its own PR, stacked in this order: Foundations,
Today, Plan, Inbox, Work, Health, Agents. Anything marked **LATER** is out of
scope for this round — the PR that touches that area ships a clear empty or
"coming soon" state instead, with a linked GitHub issue for the rest.

## Foundations

- **Card mixing.** Every section's cards are not all white: each section
  page mixes white cards with exactly one gradient hero card (the section
  colour), one near-black card tinted with the section colour, and one
  light tint card. Red/coral stays reserved for warnings and out-of-range
  values — it is never a second section's base colour. Rationale and the
  exact token rule are in ADR 0021.
- **A seventh section: Training.** Training (teal, reusing the existing
  `environment`/weather hue, `#0E97A8`) splits out of Health as its own
  top-level section, placed before Agents in the desktop nav. It ships
  this round as a "Coming soon: your training calendar" placeholder —
  Rocky (Block 13) is what will fill it. Splitting it out now, even as a
  placeholder, avoids a second nav reshuffle later. Navigation placement
  (desktop pill, phone header icon) is in ADR 0022, which amends ADR 0018.
- **Chart components.** Four shared chart primitives replace the one-off
  charts built per feature so far: trend line (axes, gridlines, usual-range
  band, dashed average line, out-of-range points marked, today's value
  labelled, per-point tooltip), bar chart with a goal line, and a progress
  ring. Each has an `aria-label` summary (not just a visual) and a light /
  dark / tint theme, since cards hosting them can be any of the three.

## Today

- Hero becomes day-progress (% of tasks + habits done for today) plus the
  next item, not a readiness number — readiness moves fully to Health.
- The weather card stays, fed by Meteo as today.
- Mourinho's check-in card is removed from Today; it moves to Work (its own
  agent's section), matching "an agent has one home section" (guidelines §2).
- A new "Needs you" strip replaces scattering decisions/overnight activity
  across the page: approvals waiting plus each agent's overnight digest,
  grouped by agent, collapsed by default with an honest empty state
  ("Nothing needs you right now").
- Habits keep their one tick-in point here; no other screen gets a checkbox
  for them (Health's habit history, below, is read-only).

## Plan

- Week becomes the default view (seven columns, Mon–Sun, today highlighted,
  a per-day load bar from tasks + estimated hours, warning colour above
  roughly 8 h). List and Month stay reachable, not removed.
- Drag and drop moves a task between days, or out of the dateless "No date"
  list, without opening the edit form.
- The field-based "Add task" form is replaced by natural-language add only,
  with an explicit priority control (High / Medium / Low, Medium default)
  next to it — priority is a new column on `Task` (migration), not inferred.
- Task cards show priority as a left border + chip, plus time, section tag,
  and an email chip when the task came from Inbox.
- A task created from an email stores that link both ways: the task shows
  "From email", the source email shows "Task · <date>" in Inbox, and
  completing the task marks that email thread handled.

## Inbox

- Pat stops drafting replies unattended. The detail panel gets a
  "Draft a reply" button (optional instruction text); drafting is an
  Ollama job like today, still gated behind Approve — only the trigger
  moves from automatic to on-request.
- VIP senders (a person or a whole domain) get their own model, a starred
  marker, their own filter, top sort order in Inbox, and a line in Today's
  "Needs you".
- A weekly "Promotions clean-up" card ranks promotional senders by volume
  vs. opens. "Unsubscribe" only opens that sender's own unsubscribe link —
  Nexo never unsubscribes or deletes on its own; "Keep" just hides the card
  entry for that sender.
- A Telegram alerts settings card stores per-category switches (VIP,
  Important, Jobs, Scheduling, Admin, Promotions-as-weekly-digest-only) and
  quiet hours (23:00–08:00 default). **LATER:** sending the actual
  notifications and their inline actions (Add to Plan, Draft reply, Snooze,
  Done, VIP off, Open in Nexo) — this round only stores the settings a user
  can already see and change; nothing is sent from them yet. Tracked in a
  linked issue, and every inline action is designed from the start to need
  its own Approve before anything is sent, same as a drafted reply.

## Work

- Daily check-in moves here from Today (Mourinho's), answerable in place.
  **LATER:** asking it over Telegram at 09:30 — tracked in a linked issue.
- Applications gets a 7-day no-reply rule: a highlighted "Follow up" task is
  added to Plan automatically, with "Draft follow-up" (on request only) and
  "Snooze 3 d" next to the application.
- A new "What the market asks for" card reads matching offers' requirements,
  splits each skill into "On your CV" vs. "Gap", and can add a learning task
  to Plan for a gap.
- News becomes a magazine layout (one featured story + a ranked list),
  filterable by topic and by Today/This week, each item linking to its
  source. Sources are a configurable list of public RSS feeds plus GDELT
  (already public data under its existing terms — see `progress.md`); it
  ships with 2–3 example feeds and a linked issue for the owner to pick the
  final list, since that choice is personal, not technical.
- LinkedIn planning keeps five weekly slots; an approved slot also creates a
  "Publish" task on Plan for its day, so the two don't drift apart.

## Health (Training split out)

- Sleep becomes the first, dark hero card: a ring (hours asleep vs. goal),
  a Deep/REM/Light stage bar, efficiency, bed times, and a 7-night history
  with a goal line (nights under 6 h marked in coral, the one place this
  section borrows the warning colour).
- Movement sits beside it: a ring plus a 14-day step bar chart with a goal
  line.
- Three 28-day trend cards (HRV, resting heart rate, steps) each show the
  average, usual range, min and max, with a 7 d/28 d/90 d range selector —
  one shared chart component (see Foundations), not three bespoke ones.
- Habits here become a read-only 28-day history (completion %, current and
  best streak) — ticking stays on Today only, per the existing rule.
- Readiness, the energy journal, the standalone sleep-duration chart and the
  old weekly summary card are removed — readiness folds into the sleep
  card's own numbers instead of a separate score. **LATER:** a numbers-only
  weekly summary sent to Telegram on Sundays — tracked in a linked issue.
  All health data stays local-only (Ollama), unchanged from today.

## Agents

- A "Dashboard / Room" toggle is added to the header; Room is a "Coming
  soon" placeholder this round (no agreed design yet for a spatial view).
- A new "Today's timeline" dark card replaces the 14-day run grid as the
  default view: one row per agent across a 00:00–24:00 axis, a block per
  run (cloud / your PC / failed / planned), a now-line, and a tooltip with
  time, duration and result. The 14-day grid and the hand-offs map are
  removed — the timeline is the one place that shows "what ran when";
  per-agent run history remains reachable from each agent's own page.
- A new "Your PC" card tracks the local worker directly: online/offline and
  last heartbeat, Ollama status, workers, queue length and oldest job,
  missed runs in the last 7 days, and the existing 18 h offline rule
  (`LOCAL_WORKER_OFFLINE_THRESHOLD`) — surfacing data the backend already
  computes, not new agent logic.
- Per-agent controls (Dry run/Live, Run now, Pause) move into their own
  card and every one of them asks for confirmation before it takes effect.
- A new "Your decisions log" lists approved/edited/rejected items with time
  and agent, filterable, kept for 90 days.
- A new "Cost and usage" dark card shows €0.00 this month plus usage against
  each free-tier limit in play (Gemini, Ollama CPU time, GitHub Actions
  minutes, Neon storage, Render hours, weather API calls), with Centinela
  warning at 80% of any of them. **LATER if the alerting rule turns out
  non-trivial** (it depends on exposing each provider's own usage number
  consistently) — tracked in a linked issue if deferred; the usage display
  itself is not optional and ships this round regardless.

## Out of scope for this round

Nothing in the agent platform's own rules changes: agents still only
propose, the rules engine still decides, and every new control above is a
view onto that existing approval flow, not a new way around it.
