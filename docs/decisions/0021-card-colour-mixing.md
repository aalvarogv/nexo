# ADR 0021 — One gradient, one dark and one tint card per section

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

Since the 2026-12-24 redesign, every section page has been built almost
entirely from white cards, with a single gradient hero card at the top for
the section's one headline number (`docs/design/ui-guidelines.md` §6, "Hero
card"). As sections have grown richer (Health's sleep and movement cards,
Work's best-match and check-in cards, Agents' new PC and cost cards), an
all-white body around one coloured hero reads as flat and makes it harder to
tell which cards are "the important ones" at a glance.

## Decision

Each section page mixes exactly four card treatments, never more than one of
the non-white three at a time:

1. **One gradient hero card** — unchanged from the existing rule (§6), the
   section's diagonal gradient, white text, the single most important
   number.
2. **One near-black card, tinted with the section colour** — `ink` as the
   base, a low-opacity wash of the section's `accent` colour mixed in
   (`color-mix(in srgb, var(--rd-<section>-accent) 12%, var(--rd-ink) 88%)`
   or equivalent), white/light text. Reserved for the card that needs
   visual weight without being the hero (e.g. Health's sleep card, Agents'
   "Your PC" and "Cost and usage", Inbox's VIP card, Work's check-in card).
3. **One light tint card** — the section's existing `tint` background and
   `strong` text (already defined per section in §3), used for one
   supporting card per page (e.g. Work's "What the market asks for", the
   Inbox Telegram settings card).
4. **Everything else stays a plain white card**, as before.

Red/coral (`#D9381F`/the warning colour) is never used as a section's own
base colour for this mixing — it stays reserved for warnings and
out-of-range values (health metrics outside range, overdue pipeline items),
even inside a section whose own accent is a different colour. Today is the
one section whose own accent happens to be red/coral; its hero and dark/tint
cards still use that colour normally; the rule only forbids *borrowing*
red/coral as decoration in another section.

This is a page-composition rule, not a new token set: the near-black and
tint treatments reuse each section's existing `accent`/`strong`/`tint`
tokens (§3) plus the existing neutral `ink`, so no new colour values are
introduced.

## Alternatives considered

- **A fixed slot per treatment** (e.g. "the second card on every page is
  always dark"): rejected — which card deserves the weight differs by
  section (Health: sleep; Agents: cost; Inbox: VIP), so the rule picks the
  *count* per treatment, not a fixed position.
- **Let every card use its own gradient or tint for the sake of visual
  consistency with the hero:** rejected — this is exactly the problem this
  ADR fixes; too much colour on one page competes with the hero's single
  focus (guidelines §1, principle 3).

## Consequences

- **Positive:** each section page gets a visual hierarchy beyond "hero, then
  everything else the same", without adding new tokens or a new theming
  system.
- **Negative:** choosing which card gets the dark treatment and which gets
  the tint treatment is a per-section, by-hand decision (made in each
  section's own PR this round), not something a shared component can pick
  automatically.
