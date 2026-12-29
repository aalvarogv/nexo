import { describe, expect, test } from "bun:test"

import { BOTTOM_NAV_ITEMS, NAV_ITEMS } from "./nav-items"

describe("nav-items", () => {
  test("Training sits directly before Agents in the desktop nav", () => {
    const titles = NAV_ITEMS.map((item) => item.title)
    expect(titles.indexOf("Training")).toBe(titles.indexOf("Agents") - 1)
  })

  test("the phone bottom bar excludes both Agents and Training (ADR 0022)", () => {
    const titles = BOTTOM_NAV_ITEMS.map((item) => item.title)
    expect(titles).not.toContain("Agents")
    expect(titles).not.toContain("Training")
    expect(titles).toEqual(["Today", "Plan", "Inbox", "Work", "Health"])
  })
})
