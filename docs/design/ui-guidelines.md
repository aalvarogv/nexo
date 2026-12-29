# Nexo UI guidelines

This document is the single source of truth for Nexo's interface: information
architecture, visual tokens, components, motion, accessibility and copy. Every
screen follows it. Static reference screens for the current redesign (desktop
at 1440 px, phone at 390 px) are kept privately outside the repository; where
this document and a reference screen disagree, this document wins.

## 1. Principles

1. **Organised around the owner's life, not the system.** Sections are areas
   of life (Plan, Inbox, Work, Health). Agents live inside the section they
   serve; the Agents section is the control room, not the place to use them.
2. **Outcomes before process.** A screen first says what happened or what is
   needed ("2 replies drafted, waiting for you"), then how.
3. **One focus per screen.** Each section has one hero card in its colour with
   the single most important number of the moment.
4. **Every number has context.** A value is always paired with a comparison,
   target or reason ("5.8 h · 1.3 h below your baseline").
5. **Decisions are never hidden.** Anything waiting for approval is reachable
   in one tap from Today and from its section.
6. **Calm.** Light surfaces, generous spacing, colour only where it carries
   meaning.

## 2. Information architecture

| Section | Purpose | Agents that live here | Main content |
|---|---|---|---|
| Today | What matters now | Summary of all | Day progress, decisions waiting, overnight agent activity, weather, readiness, today's plan, habits, capture |
| Plan | Tasks, calendar, week | Casio | Week strip, natural-language add, tasks grouped by date, week in numbers, by section |
| Inbox | Mail and replies | Pat | Drafts waiting, category filters, mail list with summaries and extracted items, mail detail with draft reply |
| Work | Job search and personal brand | Florentino, Mourinho | Best match, company news, applications pipeline, new offers, LinkedIn plan and drafts |
| Health | Body, habits | Baymax | Sleep, movement, 28-day trend charts, habits with streaks |
| Training | Weekly training plan | Rocky | Placeholder for now ("Coming soon: your training calendar") — see ADR 0022 |
| Agents | Control room | All | Today's timeline, your PC, per-agent controls, decisions log, cost and usage |

An agent may surface items in other sections (Pat's job emails appear in Work),
but it has one home section.

### Navigation

- **Desktop:** top bar of white pills — logo (left), section navigation
  (centre), user (right). The active section is a black pill with white text;
  every section shows a 7 px dot in its colour. Training sits as its own pill
  directly before Agents (ADR 0022). No separate quick-action rail:
  adding a task lives in Plan, approvals in the Agents section (and its own
  "View approvals" link), settings in the user menu — each already one click
  away, so a second path to the same place would only be redundant chrome.
- **Phone:** floating bottom bar with Today, Plan, Inbox, Work, Health
  (active = black pill) — unchanged at five slots. Agents and Training are
  both reached from icons in the top-right corner instead (ADR 0022);
  Agents' icon shows a red dot when something has failed. A floating black
  "+" button above the bar opens capture.
- **Command palette:** Ctrl/Cmd + K to jump to any section or create a task.
- Agent detail is a drawer or page reached from the control room or the
  agent's section; there is no sidebar.

## 3. Colour

### Neutrals

| Token | Value | Use |
|---|---|---|
| `canvas` | `#EEEDF1` | App background |
| `surface` | `#FFFFFF` | Cards, pills, bars |
| `surface-subtle` | `#F6F5F8` | Inner blocks inside cards |
| `divider` | `#F0EFF3` | Row separators, neutral chips |
| `ink` | `#1B1B1F` | Primary text, primary buttons, active nav |
| `ink-2` | `#3A3A42` | Secondary text, inactive nav |
| `muted` | `#62626C` | Meta text, captions (min. 4.5:1 on white) |
| `done` | `#6E6D78` | Completed items (with line-through) |
| `border-strong` | `#C4C3CC` | Unchecked checkboxes |
| `brand` | `#D9381F` | Logo mark, notification dot |

### Section colours

Each section has four values. `accent` is for dots, bars, checks and icons;
`strong` is for text on `tint`; `tint` is for chips and selected rows; the
hero gradient is for the section's hero card (white text on it passes 4.5:1).

| Section | accent | strong | tint | Hero gradient (135°) |
|---|---|---|---|---|
| Today | `#D9381F` | `#A9221A` | `#FDEBE7` | `#D9381F → #A9221A` |
| Plan | `#2F6FE0` | `#1748A8` | `#E8F0FE` | `#2F6FE0 → #1748A8` |
| Inbox | `#7C5CFF` | `#5B3FD6` | `#EFEAFF` | `#6A4BF0 → #4A2FC0` |
| Work | `#E07A12` | `#9A4A06` | `#FDF0E2` | `#B5530A → #7E3A06` |
| Health | `#1F9A63` | `#136B47` | `#E3F5EC` | `#137F50 → #0C5536` |
| Training | `#0E97A8` | `#0B6B78` | `#E0F4F6` | `#0E97A8 → #0B6B78` |
| Agents | `#C8285E` | `#9C1D4A` | `#FBE6EE` | `#C8285E → #8E1A45` |
| Environment (weather) | `#0E97A8` | `#0B6B78` | `#E0F4F6` | — |

Training deliberately reuses the Environment/weather hue (ADR 0022) — it is
its own section with its own hero gradient, unlike Environment, which has no
nav entry or hero card of its own.

Hero cards add a soft radial highlight in a lighter version of the section
colour (top right, about 50% opacity, fading to transparent).

Task and item tags use the colour of the life area they belong to (Work,
Study, Health, Personal), not the agent that created them. Personal uses the
neutral chip (`divider` / `ink-2`).

### Status

Status never relies on colour alone: every state also has its own shape.

| State | Colour | Shape |
|---|---|---|
| Succeeded | `#1F9A63` | Filled square |
| Running | `#2F6FE0` | Filled square; status dot pulses |
| Failed | `#D9381F` | Square with a hollow centre |
| Dry run | `#8A8994` | Dashed outline |
| Not run | `#E4E3EA` | Filled light square |

## 4. Typography

Font: **Inter** (400, 500, 600, 700). Numbers use tabular figures where they
align in columns.

| Role | Desktop | Phone | Weight | Tracking |
|---|---|---|---|---|
| Hero number | 64–72 px | 48–56 px | 700 | −0.03em |
| Page title (h1) | 40 px | 30 px | 700 | −0.02em |
| Card title (h2) | 18 px | 17 px | 700 | 0 |
| Metric number | 36–56 px | 40 px | 700 | −0.02em |
| Body | 14–15 px | 14 px | 400–500 | 0 |
| Meta, captions | 12–13 px | 12–13 px | 400–500 | 0 |
| Chips, labels | 11–12 px | 11–12 px | 600 | 0 |

Units sit next to the number in a smaller size and `muted` colour
("5.8 h", "58 bpm").

## 5. Shape and spacing

- Radius: hero and cards 24 px (22 px on phone); inner blocks 16–18 px;
  checkboxes and avatars round; buttons, chips, nav and inputs fully rounded
  (999 px).
- Card padding 22 px (16 px on phone); hero padding 24 px (18–20 px on phone).
- Gaps between cards 18–20 px (12–14 px on phone).
- Rows: minimum height 48 px, separated by a 1 px `divider` line.
- No card borders and no resting shadows; depth comes from white on `canvas`.
  Only floating elements (bottom bar, "+" button) and hovered cards have a
  shadow.

## 6. Components

- **Card mixing (ADR 0021):** a section page uses exactly one gradient hero
  card, one near-black card tinted with the section's `accent` colour, and
  one light `tint` card — never more than one of each. Every other card on
  the page is plain white. Red/coral is never borrowed as a section's own
  dark/tint colour; it stays reserved for warnings and out-of-range values.
- **Chart components** (`components/charts/`), each with light/dark/tint
  themes to match whichever of the four card treatments hosts it, and a
  real `aria-label` summarising the data in one sentence (never a chart
  with no text equivalent):
  - **Trend line:** x/y axes with labels, gridlines, a shaded usual-range
    band, a dashed average line, out-of-range points marked with a hollow
    warning-coloured ring (shape, not only colour, per §8), today's value
    labelled inline, and a tooltip per point.
  - **Bar chart:** axis plus an optional dashed goal line; a bar can be
    marked in the warning colour instead of the section's accent (e.g. a
    night under a sleep goal).
  - **Progress ring:** a value against a goal as a percentage ring, with
    the value centred inside it.
- **Hero card:** section gradient, white text, a tag pill top left
  ("Your day", "Readiness · Amber"), one large number with a short label, an
  optional progress bar (white on 22% white), one white pill button with
  section-coloured text.
- **Card:** white, title (h2) and a right-aligned link or count chip.
- **List row:** leading checkbox, avatar or time; title and meta; trailing tag
  or action.
- **Agent avatar:** circle with the agent's initial, section `tint` background
  and `strong` text.
- **Buttons:** primary = black pill; section action = accent pill (approve,
  add); on hero = white pill; tertiary = text only. Minimum 44 × 44 px.
- **Chips and tags:** pill, 11–12 px, `tint` background and `strong` text.
- **Segmented control:** white pill container, active segment black.
- **Approval card:** source agent and expiry, the proposed change in one
  sentence, then Approve (accent), Edit (black), Reject (text). Expired items
  show "Expired" and no actions.
- **Draft reply:** text in a `surface-subtle` block, and a line saying what
  approving does ("Saves it to your Gmail drafts. Pat never sends.").
- **Week strip:** seven day pills with weekday, date and load; the selected
  day is the filled one, today gets a small dot when it isn't the selection.
  On Plan the strip is navigable — tap a day, arrows move a full week, a
  "Jump to today" pill appears once you've moved off the current week.
- **Day summary:** below Plan's week strip, the selected day's own Tasks,
  Habits and Events, each its own card. A day before today is read-only
  except for ticking a task (no edit/delete); habit check-ins only exist
  for today, since the habit API has no past-day check-in. Events is a
  fixed "waiting for Casio" placeholder until that agent exists — same
  never-invent rule as any other not-yet-built integration.
- **Quick add:** a single-line box (Plan) or textarea (Today's Capture) that
  parses natural language deterministically — no LLM — into a title plus an
  optional date, time and recurrence (e.g. "dentist tue 16:00", "gym mon wed
  fri until 31 jan"). As soon as the text parses to more than a plain title,
  a one-line preview appears below the box ("dentist · Tue · 16:00") showing
  exactly what will be created; nothing saves until the user presses the
  button. On Plan it is the only way to add a task — the field-based dialog
  is removed, and a priority control (High/Medium/Low, Medium default) sits
  next to it; a description can still be added afterwards from a task's own
  edit dialog. Capture only sorts into tasks so far — events and habits
  still route to their own screens.
- **Recurring tasks vs. habits:** both repeat, but they answer different
  questions. A recurring task (quick add's "every day" / "mon wed fri") is a
  concrete to-do that happens to repeat — each occurrence is its own `Task`
  row with its own due date, independently completable, editable "this one"
  or "all future" instances. A habit is the thing being tracked over time —
  one `Habit` row with a streak computed across its daily entries, never a
  per-day task. Use a recurring task for "take the bins out every Tuesday";
  use a habit for "meditate daily" where the point is the streak itself.
- **Run grid:** one row per agent — avatar, name, section, status, last 14 runs
  as 16 px squares (7 on phone), and the latest outcome in one sentence — a
  failed run's own plain-English cause (never its raw error), from the same
  catalogue as the failure banner below.
- **Failure banner:** top of an agent's page, above its KPIs — what happened,
  when, and what happens next (retrying / waiting for you / its next
  scheduled run / "run it again"), from a fixed catalogue of known causes,
  never a raw error message. Destructive (red) for an actual failed run;
  default (grey) for "Needs attention" when the agent is only degraded, e.g.
  waiting on the local worker. Raw technical detail (`error_type`, the full
  sanitised message) only with Developer mode on.
- **Pipeline:** one column per stage on `surface-subtle`, white mini-cards
  inside, with a warning line in `#B3261A` when action is overdue.
- **Agent detail:** what the agent did for you (KPIs and results) first; the
  owner's preferences next ("Your preferences: roles, locations, CV"); run
  history behind "Show run history". Schedules, autonomy levels, cooldowns and
  other technical settings appear only with Developer mode on (Settings).
- **Extracted item action ("Add to Plan"):** every item an agent pulls out of
  raw content (a mail's dates and tasks, today; any similar future extraction)
  is either actionable or shown as plain text — never a button that does
  nothing. The action opens a short inline confirm step with pre-filled,
  editable fields rather than saving straight away; once resolved it shows a
  final state ("Added to Plan", "Dismissed") and never offers the action
  again.

## 7. Motion

- Hover: cards lift 3–4 px with a soft shadow, 200 ms ease.
- Running agents: their status dot pulses.
- Section changes: content fades and slides 8 px, 150–250 ms.
- Countdowns update once per second from a single shared ticker.
- Under `prefers-reduced-motion: reduce`, all of the above is disabled and
  elements appear in their final state.

## 8. Accessibility

- Text contrast at least 4.5:1 (3:1 for text 24 px and larger). The `muted`
  and `done` tokens and the hero gradients are chosen to pass.
- Touch targets at least 44 × 44 px.
- Real `<button>`, `<a>`, `<input>` and `<label>` elements; icon-only buttons
  have an `aria-label`.
- Status and categories are never told apart by colour alone (shape, label or
  icon as well).
- Every screen works at 390 px.

## 9. Language and copy

- **One language: English (en-GB)**, in the app and in the repository. All
  dates, times and numbers are formatted through a single helper with a fixed
  locale, never the browser's locale:
  - Full date: "Thursday 24 December"; short: "Thu 24 Dec".
  - Time: 24-hour ("18:30").
  - Relative: "2 days ago", "Expires in 22 h".
- Nexo's own interface text is always English. Content that comes from
  outside (email subjects, job offers, company news) and text that agents
  write for someone outside Nexo (email replies, LinkedIn posts) may stay in
  its original language; it is not translated or labelled.
- **Sentence case** everywhere. No exclamation marks. No emoji.
- **Lead with the fact.** "3 tasks due · 2 decisions waiting", not
  "Welcome back!".
- **Empty states give the next useful fact**, not encouragement:
  "No tasks due today. Next: Dentist, Tue 16:00".
- Name the source of agent-created items ("From Pat", "Rain risk, flagged by
  Meteo").
- Say what an action does before it happens ("Approving saves it to your
  Gmail drafts").
- Missing data in a draft is a visible placeholder in brackets:
  `[ADD ONE CONCRETE RESULT]`.
- Numbers: thousands separator (9,412), units with a space (5.8 h, 58 bpm),
  percentages without a space (40%).
