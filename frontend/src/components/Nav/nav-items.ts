import type { Section } from "@/lib/sections"

export interface NavItem {
  title: string
  path: string
  section: Section
}

/** The redesign's 6 top-level sections, in nav order (docs/design/ui-guidelines.md §2). */
export const NAV_ITEMS: readonly NavItem[] = [
  { title: "Today", path: "/", section: "today" },
  { title: "Plan", path: "/plan", section: "plan" },
  { title: "Inbox", path: "/inbox", section: "inbox" },
  { title: "Work", path: "/work", section: "work" },
  { title: "Health", path: "/health", section: "health" },
  { title: "Agents", path: "/agents", section: "agents" },
]

/** The phone bottom bar's 5 permanent tabs — Agents moves to the header instead (§4). */
export const BOTTOM_NAV_ITEMS: readonly NavItem[] = NAV_ITEMS.filter(
  (item) => item.title !== "Agents",
)
