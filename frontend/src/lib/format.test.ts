import { describe, expect, test } from "bun:test"

import {
  formatDuration,
  formatFullDate,
  formatNumber,
  formatRelativeTime,
  formatShortDate,
  formatTime,
  formatWeekday,
} from "./format"

describe("formatRelativeTime", () => {
  const now = new Date("2026-12-24T12:00:00Z")

  test("future", () => {
    expect(formatRelativeTime("2026-12-26T12:00:00Z", now)).toBe("in 2 days")
  })

  test("past", () => {
    expect(formatRelativeTime("2026-12-23T12:00:00Z", now)).toBe("yesterday")
  })

  test("under a minute", () => {
    expect(formatRelativeTime("2026-12-24T12:00:30Z", now)).toBe("just now")
  })
})

describe("formatDuration", () => {
  test("days and hours", () => {
    expect(formatDuration(90_000)).toBe("1d 1h")
  })

  test("minutes and seconds", () => {
    expect(formatDuration(245)).toBe("4m 05s")
  })

  test("seconds only", () => {
    expect(formatDuration(12)).toBe("12s")
  })
})

describe("date and number formatting (fixed en-GB locale)", () => {
  // Local time components, not a UTC instant: the expectations below hold
  // regardless of the machine's own timezone (dev box or CI runner).
  const date = new Date(2026, 11, 24, 18, 30)

  test("full date", () => {
    expect(formatFullDate(date)).toBe("Thursday 24 December")
  })

  test("short date", () => {
    expect(formatShortDate(date)).toBe("Thu 24 Dec")
  })

  test("24-hour time", () => {
    expect(formatTime(date)).toBe("18:30")
  })

  test("thousands separator", () => {
    expect(formatNumber(9412)).toBe("9,412")
  })

  test("weekday only", () => {
    expect(formatWeekday(date)).toBe("Thursday")
  })
})
