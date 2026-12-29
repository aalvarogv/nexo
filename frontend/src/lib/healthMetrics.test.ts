import { describe, expect, test } from "bun:test"

import { summarizeTrend } from "./healthMetrics"

describe("summarizeTrend", () => {
  test("returns all zeros for an empty series", () => {
    expect(summarizeTrend([])).toEqual({
      avg: 0,
      min: 0,
      max: 0,
      usualRange: [0, 0],
    })
  })

  test("a constant series has a zero-width usual range at its own value", () => {
    const summary = summarizeTrend([50, 50, 50])
    expect(summary.avg).toBe(50)
    expect(summary.min).toBe(50)
    expect(summary.max).toBe(50)
    expect(summary.usualRange).toEqual([50, 50])
  })

  test("clamps the usual range to the data's own min and max", () => {
    const summary = summarizeTrend([10, 90])
    expect(summary.avg).toBe(50)
    expect(summary.min).toBe(10)
    expect(summary.max).toBe(90)
    expect(summary.usualRange[0]).toBeGreaterThanOrEqual(10)
    expect(summary.usualRange[1]).toBeLessThanOrEqual(90)
  })
})
