# ADR 0004 — Mobile navigation: bottom tab bar + More

- **Status:** Superseded by ADR 0018
- **Date:** 2026-12-09

## Context

`docs/design/ui-guidelines.md` §4 already called for "a bottom tab bar with the main sections" on mobile, but it was never built — the only mobile nav so far is the shadcn `Sidebar`'s built-in behaviour: a hidden off-canvas drawer (`Sheet`) opened by tapping a hamburger button in the header.

This block adds the first brand-new top-level section (Agents) and several more are planned after it (stats, habits, job applications, weekly review, calendar, mail — see the roadmap in `README.md`). Deciding the mobile nav shape now, before the sidebar's item list grows further, is cheaper than retrofitting it later.

## Decision

- **Mobile (< `md`, 768px):** a fixed bottom tab bar with three destinations — **Today**, **Tasks**, **Agents** — plus a fourth **More** button.
  - **More** does not open a new component: it calls the existing `useSidebar()`'s `setOpenMobile(true)`, reusing the sidebar's own `Sheet` as the "everything else" drawer (currently: the same three items again, plus **Admin** for superusers). Reusing it means one source of truth for the nav item list, at the cost of Today/Tasks/Agents appearing twice (once in the bar, once inside More) — an acceptable, common pattern (many apps' "More" tab repeats primary destinations) and far simpler than maintaining two separate item lists.
  - The header's hamburger `SidebarTrigger` is hidden on mobile (`md:flex hidden`): the bottom bar's **More** button replaces it, so there is exactly one way to open the drawer, not two.
- **Desktop (≥ `md`):** unchanged — the existing collapsible sidebar.
- **Which three sections get a permanent slot:** Today (the home screen), Tasks (the only other v1 section with its own route today) and Agents (this block's new section, and the one the owner will open most often while agents are new and being watched). This is a pragmatic pick for *today's* sections, not a final answer — Agenda and Mail will need slots when they ship (phases 6–7) and will likely bump one of the three into More, revisited then rather than designed for now.

## Consequences

- New component: `frontend/src/components/Sidebar/MobileTabBar.tsx`, rendered inside `_layout.tsx`'s existing `SidebarProvider`. Main content gets extra bottom padding on mobile so the fixed bar never overlaps it.
- Every future top-level section still only needs one line in `AppSidebar.tsx`'s item list to appear in **More**; only a section important enough for a permanent bottom-bar slot needs a second, explicit decision (and, per this ADR, probably bumping something else out).
- Touch targets follow the guidelines' 44×44px minimum and respect the iPhone bottom safe area (`env(safe-area-inset-bottom)`).
