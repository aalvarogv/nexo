# ADR 0020 — Remove the desktop quick-action rail

- **Status:** Accepted
- **Date:** 2026-12-26

## Context

ADR 0018 (2026-12-24) added `QuickActionRail`, a narrow floating rail to
the left of desktop page content with three shortcuts: add task,
approvals, settings. In practice all three already have a direct,
one-click path without it: adding a task lives in the Plan section
itself, approvals have their own "View approvals" link from the Agents
section, and settings are in the user menu. The rail duplicated those
paths without adding a new one ("capture" was deferred from the start,
per the component's own comment, since Today's real capture box didn't
exist yet either).

## Decision

1. Remove `QuickActionRail` and its `_layout.tsx` wiring. Desktop keeps
   only the top pill nav and user menu from ADR 0018.
2. No replacement shortcut is added — Plan, Agents and the user menu
   already cover the same three actions.
3. The phone "+" Capture FAB and the Ctrl/Cmd+K command palette (also
   from ADR 0018) are unaffected.

## Consequences

- **Positive:** one less nav surface to keep in sync as sections change;
  no UI to maintain for shortcuts that duplicated an existing path.
- **Negative:** none identified — the rail had no capability nothing
  else already provided.
- **Follow-up:** none. ADR 0018 otherwise stands; only its point 1 (the
  rail) is reversed here.
