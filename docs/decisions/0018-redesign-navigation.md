# ADR 0018 — Redesign navigation: pill nav, quick-action rail, bottom bar

- **Status:** Accepted
  Amended by ADR 0020 (point 1, the desktop quick-action rail, removed) and
  ADR 0022 (point 2, the phone header icon area now holds two icons)
- **Date:** 2026-12-24

## Context

ADR 0004 picked three permanent mobile destinations (Today, Tasks, Agents)
plus a "More" sheet, reusing the desktop sidebar's own item list, and said
explicitly that the pick was pragmatic for *that day's* sections and would
be revisited once more top-level sections existed. That day has come: the
2026-12-24 UI redesign (`docs/design/ui-guidelines.md`, replaced that day)
introduces six real top-level sections — Today, Plan, Inbox, Work, Health,
Agents — instead of three, and new reference screens
(`TodayC`/`TodayM`/`AgentsC`, kept privately outside the repo) that specify
a different navigation shape entirely: a desktop pill nav instead of a
collapsible sidebar, and a phone bottom bar with five slots instead of
three-plus-More.

## Decision

1. **Desktop (≥ `md`):** a top pill nav (`TopNav`) listing all six
   sections, plus a `QuickActionRail` down the left side for quick actions
   (create a task, jump to approvals). The collapsible `Sidebar` is
   retired.
2. **Phone (< `md`):** a fixed bottom bar (`BottomNav`) with five permanent
   slots — Today, Plan, Inbox, Work, Health — and a `MobileHeader`. Agents
   moves to a header icon (a dot signals pending approvals) instead of a
   bottom slot or a "More" sheet: every section now has a direct,
   permanent slot, so there is no overflow bucket left to design for.
3. Exactly one of the two trees mounts at a time, decided by the existing
   `useIsMobile()` hook (`matchMedia`), initialized synchronously so the
   very first paint already picks the right one — not two trees toggled by
   CSS, which would duplicate interactive controls in the DOM.
4. A shared `UserMenu` (dropdown: Settings, Admin for superusers, external
   links, log out) replaces the old sidebar footer in both nav shapes; a
   `CommandPalette` (Ctrl/Cmd+K) is added for jumping to any section or
   creating a task.
5. Old routes (`/tasks`, `/habits`, `/applications`) each become a
   redirect-only route to their new path (`/plan`, `/health`, `/work`),
   so existing links and bookmarks keep working.

## Alternatives considered

- **Keep ADR 0004's three-plus-More shape, just add more items to the
  sidebar's "More" list:** rejected — the new reference screens
  specifically call for a pill nav and a five-slot bottom bar, and with
  six sections of roughly equal importance there is no longer an obvious
  three to keep permanent and force the rest behind an extra tap.

## Consequences

- **Positive:** every section is equally one tap/click away, on both
  layouts; no "which three sections win a permanent slot" decision needed
  again as the app grows (Casio, Rocky and Lisa all land inside the
  existing six, not as new top-level slots).
- **Negative:** the new `rd-*` design tokens used by this nav have no
  `.dark` palette yet (`docs/design/ui-guidelines.md` is light-theme only
  for now), so the theme toggle is hidden until a dark palette exists
  (tracked in the Backlog) rather than shipping a partly-broken dark mode.
- **Follow-up:** supersede this ADR if the section list changes again
  (e.g. a seventh top-level section) in a way that no longer fits five
  phone slots plus a header icon.
