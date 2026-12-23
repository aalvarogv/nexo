import { describe, expect, test } from "bun:test"

import {
  isApplicationStatus,
  responseRateLabel,
  safeHref,
  scoreBand,
  statusClass,
} from "./applicationStatus"

describe("applicationStatus", () => {
  test("unknown statuses fall back to the neutral style", () => {
    expect(statusClass("interview")).toContain("domain-tasks")
    expect(statusClass("bogus")).toBe(statusClass("saved"))
    expect(isApplicationStatus("offer")).toBe(true)
    expect(isApplicationStatus("bogus")).toBe(false)
  })

  test("response rate reads as a percentage or says nothing was sent", () => {
    expect(responseRateLabel(0.333)).toBe("33% response rate")
    expect(responseRateLabel(null)).toBe("No applications sent yet")
  })

  test("score bands", () => {
    expect(scoreBand(70)).toBe("high")
    expect(scoreBand(40)).toBe("mid")
    expect(scoreBand(39)).toBe("low")
  })

  test("only web links become hrefs", () => {
    expect(safeHref("https://jobs.example/1")).toBe("https://jobs.example/1")
    expect(safeHref("javascript:alert(1)")).toBeUndefined()
    expect(safeHref(null)).toBeUndefined()
  })
})
