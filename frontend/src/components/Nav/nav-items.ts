import type { Section } from "@/lib/sections"

export interface NavItem {
  title: string
  path: string
  section: Section
}

/** The redesign's 7 top-level sections, in nav order (docs/design/ui-guidelines.md §2). */
export const NAV_ITEMS: readonly NavItem[] = [
  { title: "Today", path: "/", section: "today" },
  { title: "Plan", path: "/plan", section: "plan" },
  { title: "Inbox", path: "/inbox", section: "inbox" },
  { title: "Work", path: "/work", section: "work" },
  { title: "Health", path: "/health", section: "health" },
  { title: "Training", path: "/training", section: "training" },
  { title: "Agents", path: "/agents", section: "agents" },
]

const HEADER_ONLY_TITLES = new Set(["Agents", "Training"])

/** The phone bottom bar's 5 permanent tabs — Agents and Training move to the header instead (ADR 0022). */
export const BOTTOM_NAV_ITEMS: readonly NavItem[] = NAV_ITEMS.filter(
  (item) => !HEADER_ONLY_TITLES.has(item.title),
)
