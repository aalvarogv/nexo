# ADR 0022 — Training splits out of Health as its own section

- **Status:** Accepted
  Amends ADR 0018, point 2 (the phone five-slot bottom bar)
- **Date:** 2026-12-29

## Context

ADR 0018 fixed the redesign's navigation around six top-level sections —
Today, Plan, Inbox, Work, Health, Agents — reasoning that "every section now
has a direct, permanent slot, so there is no overflow bucket left to design
for." Rocky (Block 13, not started) is a weekly training plan (gym +
running) that reads Baymax's readiness and Meteo's forecast; it does not fit
naturally as one more card on Health, which is about the body's own signals
(sleep, movement, vitals, habits), not a calendar of planned sessions. A
seventh section, Training, is needed before Rocky ships — and this round
ships its placeholder now rather than reshuffling navigation again later.

## Decision

1. **A seventh section, `training`**, coloured teal (`#0E97A8`), reusing
   the hue already defined for the weather/`environment` domain — training
   and weather are closely related (outdoor sessions, Meteo's forecast
   feeding Rocky) and sharing the hue makes that link visible rather than
   introducing an eighth unrelated colour.
2. **Desktop:** `training` is added to `NAV_ITEMS` directly before
   `agents`, as a seventh pill — unlike 2026-12-24's six, which filled the
   nav exactly, there was already headroom for one more before it crowds.
3. **Phone:** the bottom bar stays at its existing five permanent slots
   (Today, Plan, Inbox, Work, Health) — ADR 0018's reasoning not to force a
   sixth section behind an extra tap doesn't scale to a seventh on a
   320–390 px bar. Training joins Agents as a second icon in the header
   instead (`MobileHeader`), rather than displacing one of the five or
   reopening a "More" overflow sheet that ADR 0018 deliberately removed.
   This amends ADR 0018 point 2: the header icon area now holds two icons,
   not one.
4. **This round ships Training as a placeholder page only**
   ("Coming soon: your training calendar") — no new agent, no new data
   model. The section, its nav entries and its route exist now so Rocky
   (Block 13) lands inside an existing section instead of triggering a
   second navigation change.

## Alternatives considered

- **Keep Training inside Health as a tab or a card:** rejected — training
  is planned activity (what Rocky schedules), not a body signal Health
  tracks; conflating them would make Health's own hero/card mix (ADR 0021)
  harder to reason about once Rocky's weekly plan needs real space.
- **Give Training a sixth bottom-bar slot and move something else to the
  header:** rejected — no existing section is a better fit for the header
  than Agents already is (control room, not daily-use), and picking one of
  Today/Plan/Inbox/Work/Health to demote back behind a tap undoes exactly
  what ADR 0018 was for.

## Consequences

- **Positive:** Rocky has a home before it's built; no further navigation
  ADR is needed for Block 13 itself.
- **Negative:** the phone header icon area now needs to support more than
  one icon (space, `aria-label`s, the existing approvals dot) — still
  simple, but no longer exactly the single-icon shape ADR 0018 described.
- **Follow-up:** if an eighth top-level section is ever proposed, the phone
  header icon area is the thing to re-examine first, not the bottom bar.
