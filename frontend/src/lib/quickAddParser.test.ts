import { describe, expect, test } from "bun:test"
import { DEFAULT_RECURRENCE_COUNT, parseQuickAdd } from "./quickAddParser"

// Thursday 24 December 2026.
const TODAY = new Date(2026, 11, 24)

describe("parseQuickAdd — dates", () => {
  test("a weekday alone resolves to its next occurrence, strips it from the title", () => {
    const result = parseQuickAdd("dentist Tue 16:00", TODAY)
    expect(result.title).toBe("dentist")
    expect(result.dueDate).toBe("2026-12-29") // next Tuesday after Thu 24 Dec
    expect(result.dueTime).toBe("16:00")
    expect(result.recurrence).toBeUndefined()
  })

  test("today's own weekday resolves to today, not next week", () => {
    const result = parseQuickAdd("standup thu", TODAY)
    expect(result.dueDate).toBe("2026-12-24")
  })

  test("a full weekday name is recognised too", () => {
    const result = parseQuickAdd("call dentist monday", TODAY)
    expect(result.dueDate).toBe("2026-12-28")
    expect(result.title).toBe("call dentist")
  })

  test("tomorrow", () => {
    const result = parseQuickAdd("buy milk tomorrow", TODAY)
    expect(result.title).toBe("buy milk")
    expect(result.dueDate).toBe("2026-12-25")
  })

  test("today", () => {
    const result = parseQuickAdd("call mom today", TODAY)
    expect(result.dueDate).toBe("2026-12-24")
    expect(result.title).toBe("call mom")
  })

  test("day + month, still ahead this year", () => {
    const result = parseQuickAdd("open presents 24 dec", TODAY)
    expect(result.dueDate).toBe("2026-12-24")
    expect(result.title).toBe("open presents")
  })

  test("day + month already past this year rolls to next year", () => {
    const afterChristmas = new Date(2026, 11, 26)
    const result = parseQuickAdd("resolutions 1 jan", afterChristmas)
    expect(result.dueDate).toBe("2027-01-01")
  })

  test("a non-existent day + month is left as plain text, not guessed", () => {
    const result = parseQuickAdd("something 31 feb", TODAY)
    expect(result.dueDate).toBeUndefined()
    expect(result.title).toBe("something 31 feb")
  })

  test("no date or time at all leaves a plain title", () => {
    const result = parseQuickAdd("buy milk", TODAY)
    expect(result.title).toBe("buy milk")
    expect(result.dueDate).toBeUndefined()
    expect(result.dueTime).toBeUndefined()
    expect(result.recurrence).toBeUndefined()
  })
})

describe("parseQuickAdd — times", () => {
  test("24-hour time", () => {
    const result = parseQuickAdd("dentist tue 16:00", TODAY)
    expect(result.dueTime).toBe("16:00")
  })

  test("12-hour time without minutes", () => {
    const result = parseQuickAdd("call mom 4pm", TODAY)
    expect(result.dueTime).toBe("16:00")
    expect(result.title).toBe("call mom")
  })

  test("12-hour time with minutes", () => {
    const result = parseQuickAdd("call bank 4:30pm", TODAY)
    expect(result.dueTime).toBe("16:30")
  })

  test("12am and 12pm are midnight and noon", () => {
    expect(parseQuickAdd("x 12am", TODAY).dueTime).toBe("00:00")
    expect(parseQuickAdd("x 12pm", TODAY).dueTime).toBe("12:00")
  })
})

describe("parseQuickAdd — duration", () => {
  test("minutes only", () => {
    const result = parseQuickAdd("gym 30m", TODAY)
    expect(result.durationMinutes).toBe(30)
    expect(result.title).toBe("gym")
  })

  test("hours only", () => {
    const result = parseQuickAdd("deep work 1h", TODAY)
    expect(result.durationMinutes).toBe(60)
    expect(result.title).toBe("deep work")
  })

  test("combined hours and minutes", () => {
    const result = parseQuickAdd("workshop 1h30m", TODAY)
    expect(result.durationMinutes).toBe(90)
    expect(result.title).toBe("workshop")
  })

  test("is undefined when nothing matches", () => {
    const result = parseQuickAdd("dentist tue 16:00", TODAY)
    expect(result.durationMinutes).toBeUndefined()
  })
})

describe("parseQuickAdd — recurrence", () => {
  test("every day defaults its end count when no bound is given", () => {
    const result = parseQuickAdd("water plants every day", TODAY)
    expect(result.title).toBe("water plants")
    expect(result.dueDate).toBe("2026-12-24") // starts today
    expect(result.recurrence).toEqual({
      frequency: "daily",
      endCount: DEFAULT_RECURRENCE_COUNT,
      defaultedEndCount: true,
    })
  })

  test("two or more weekdays trigger a weekly recurrence", () => {
    const result = parseQuickAdd("gym mon wed fri", TODAY)
    expect(result.title).toBe("gym")
    expect(result.recurrence?.frequency).toBe("weekly")
    expect(result.recurrence?.weekdays).toEqual(["mon", "wed", "fri"])
    // Thu 24 Dec isn't in the set — starts at the next match, Fri 25 Dec.
    expect(result.dueDate).toBe("2026-12-25")
  })

  test("a single weekday does not trigger recurrence", () => {
    const result = parseQuickAdd("standup mon", TODAY)
    expect(result.recurrence).toBeUndefined()
    expect(result.dueDate).toBe("2026-12-28")
  })

  test('"until <date>" bounds a recurrence by end date', () => {
    const result = parseQuickAdd("gym mon wed fri until 31 jan", TODAY)
    expect(result.recurrence?.endDate).toBe("2027-01-31")
    expect(result.recurrence?.endCount).toBeUndefined()
    expect(result.recurrence?.defaultedEndCount).toBeUndefined()
    expect(result.title).toBe("gym")
  })

  test('"for <N> days" bounds a recurrence by count', () => {
    const result = parseQuickAdd("gym mon wed fri for 5 days", TODAY)
    expect(result.recurrence?.endCount).toBe(5)
    expect(result.recurrence?.defaultedEndCount).toBeUndefined()
    expect(result.recurrence?.endDate).toBeUndefined()
    expect(result.title).toBe("gym")
  })

  test('"for N days" alone, with no recurrence trigger, is left as plain text', () => {
    const result = parseQuickAdd("renew pass for 5 days", TODAY)
    expect(result.recurrence).toBeUndefined()
    expect(result.title).toBe("renew pass for 5 days")
  })

  test("a time still parses alongside a recurrence trigger", () => {
    const result = parseQuickAdd("gym mon wed fri 07:00", TODAY)
    expect(result.dueTime).toBe("07:00")
    expect(result.recurrence?.frequency).toBe("weekly")
    expect(result.title).toBe("gym")
  })
})
