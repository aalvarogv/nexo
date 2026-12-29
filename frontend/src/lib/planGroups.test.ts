import { describe, expect, test } from "bun:test"
import type { TaskPublic } from "@/client"
import {
  completedThisWeek,
  dayLoadHours,
  formatLoadDuration,
  groupTasksByDueDate,
  isoWeekNumber,
  isValidIsoDate,
  monthGridDates,
  shiftIsoDate,
  startOfWeek,
  tasksForDate,
  toLocalIsoDate,
  weekDates,
  weekHeroStats,
} from "./planGroups"

// Thursday 24 December 2026, this week's Monday is 21 Dec, Sunday is 27 Dec.
const TODAY = "2026-12-24"

let nextId = 0
function task(overrides: Partial<TaskPublic> = {}): TaskPublic {
  nextId += 1
  return {
    id: `task-${nextId}`,
    owner_id: "owner",
    title: overrides.title ?? `Task ${nextId}`,
    is_completed: false,
    due_date: null,
    due_time: null,
    completed_at: null,
    ...overrides,
  }
}

describe("toLocalIsoDate", () => {
  test("pads single-digit months and days", () => {
    expect(toLocalIsoDate(new Date(2026, 0, 5))).toBe("2026-01-05")
  })

  test("reads the local calendar day, not the UTC one", () => {
    // 23:30 local time is still "today" in every timezone, including ones
    // where that instant has already rolled over to the next UTC day.
    const lateTonight = new Date(2026, 11, 24, 23, 30)
    expect(toLocalIsoDate(lateTonight)).toBe("2026-12-24")
  })
})

describe("startOfWeek / weekDates", () => {
  test("startOfWeek returns the Monday of the given date's week", () => {
    expect(startOfWeek(TODAY)).toBe("2026-12-21")
  })

  test("startOfWeek on a Sunday still returns that week's Monday", () => {
    expect(startOfWeek("2026-12-27")).toBe("2026-12-21")
  })

  test("weekDates returns all seven days, Monday first", () => {
    expect(weekDates(TODAY)).toEqual([
      "2026-12-21",
      "2026-12-22",
      "2026-12-23",
      "2026-12-24",
      "2026-12-25",
      "2026-12-26",
      "2026-12-27",
    ])
  })
})

describe("groupTasksByDueDate", () => {
  test("buckets Overdue, Today, Tomorrow, remaining weekdays, Later and No date", () => {
    const tasks = [
      task({ title: "Lease", due_date: "2026-12-22" }), // overdue
      task({ title: "Chapter", due_date: TODAY }), // today
      task({ title: "Lunch", due_date: "2026-12-25" }), // tomorrow
      task({ title: "Call", due_date: "2026-12-28" }), // next week -> Later
      task({ title: "Gym", due_date: null }), // no date
    ]

    const groups = groupTasksByDueDate(tasks, TODAY)
    expect(groups.map((g) => g.label)).toEqual([
      "Overdue",
      "Today",
      "Tomorrow",
      "Later",
      "No date",
    ])
    expect(groups[0]?.tasks[0]?.title).toBe("Lease")
  })

  test("labels the rest of this week by weekday name", () => {
    const saturday = task({ title: "Market", due_date: "2026-12-26" })
    const groups = groupTasksByDueDate([saturday], TODAY)
    expect(groups.map((g) => g.label)).toEqual(["Saturday"])
  })

  test("excludes completed tasks entirely, even if overdue", () => {
    const done = task({
      title: "Old",
      due_date: "2026-12-20",
      is_completed: true,
      completed_at: "2026-12-21T10:00:00Z",
    })
    expect(groupTasksByDueDate([done], TODAY)).toEqual([])
  })

  test("still shows a task completed today, struck-through, in its own bucket", () => {
    const doneToday = task({
      title: "Shopping",
      due_date: TODAY,
      is_completed: true,
      completed_at: `${TODAY}T09:00:00Z`,
    })
    const groups = groupTasksByDueDate([doneToday], TODAY)
    expect(groups).toEqual([{ label: "Today", tasks: [doneToday] }])
  })
})

describe("completedThisWeek", () => {
  test("includes a task completed within the last 7 days", () => {
    const recent = task({
      is_completed: true,
      completed_at: "2026-12-20T09:00:00Z",
    })
    expect(completedThisWeek([recent], TODAY)).toEqual([recent])
  })

  test("excludes a task completed today (still shown in its date bucket instead)", () => {
    const doneToday = task({
      is_completed: true,
      completed_at: `${TODAY}T09:00:00Z`,
    })
    expect(completedThisWeek([doneToday], TODAY)).toEqual([])
  })

  test("excludes a task completed more than 7 days ago", () => {
    const old = task({
      is_completed: true,
      completed_at: "2026-12-01T09:00:00Z",
    })
    expect(completedThisWeek([old], TODAY)).toEqual([])
  })

  test("excludes incomplete tasks", () => {
    const pending = task({ is_completed: false })
    expect(completedThisWeek([pending], TODAY)).toEqual([])
  })
})

describe("weekHeroStats", () => {
  test("counts only tasks due this week for total/done, and any incomplete overdue task", () => {
    const stats = weekHeroStats(
      [
        task({ due_date: "2026-12-22", is_completed: true }), // this week, done
        task({ due_date: TODAY, is_completed: false }), // this week, not done
        task({ due_date: "2026-12-28", is_completed: false }), // next week
        task({ due_date: "2026-12-20", is_completed: false }), // overdue, last week
      ],
      TODAY,
    )
    expect(stats.total).toBe(2)
    expect(stats.done).toBe(1)
    expect(stats.overdue).toBe(1)
    expect(stats.dueCountByDate["2026-12-22"]).toBe(1)
    expect(stats.dueCountByDate[TODAY]).toBe(1)
    expect(stats.dueCountByDate["2026-12-26"]).toBe(0)
  })

  test("summarises a different week than today's when weekIso points elsewhere", () => {
    const stats = weekHeroStats(
      [
        task({ due_date: "2026-12-29", is_completed: true }), // next week
        task({ due_date: TODAY, is_completed: false }), // this week, irrelevant here
        task({ due_date: "2026-12-20", is_completed: false }), // overdue vs. real today
      ],
      "2026-12-29", // viewing next week
      TODAY, // but today is still the 24th
    )
    expect(stats.total).toBe(1)
    expect(stats.done).toBe(1)
    // Overdue stays anchored to the real today, not the viewed week.
    expect(stats.overdue).toBe(1)
  })
})

describe("isValidIsoDate", () => {
  test("accepts a real calendar date", () => {
    expect(isValidIsoDate(TODAY)).toBe(true)
  })

  test("rejects a shape-correct but non-existent date", () => {
    // Without this check, `new Date("2026-13-40...")` is an Invalid Date
    // whose own local-day read comes back as the literal "NaN-NaN-NaN".
    expect(isValidIsoDate("2026-13-40")).toBe(false)
  })

  test("rejects 31 February, which JS would otherwise roll into March", () => {
    expect(isValidIsoDate("2026-02-31")).toBe(false)
  })
})

describe("shiftIsoDate", () => {
  test("moves forward across a month boundary", () => {
    expect(shiftIsoDate("2026-12-29", 7)).toBe("2027-01-05")
  })

  test("moves backward", () => {
    expect(shiftIsoDate(TODAY, -7)).toBe("2026-12-17")
  })
})

describe("tasksForDate", () => {
  test("returns only tasks due that day, done and not done, due time first", () => {
    const late = task({ title: "Late", due_date: TODAY, due_time: "18:00:00" })
    const early = task({
      title: "Early",
      due_date: TODAY,
      due_time: "08:00:00",
    })
    const noTime = task({ title: "No time", due_date: TODAY, due_time: null })
    const otherDay = task({ title: "Other day", due_date: "2026-12-25" })
    const done = task({
      title: "Done",
      due_date: TODAY,
      due_time: "09:00:00",
      is_completed: true,
    })

    expect(tasksForDate([late, early, noTime, otherDay, done], TODAY)).toEqual([
      noTime,
      early,
      done,
      late,
    ])
  })
})

describe("isoWeekNumber", () => {
  test("2024-01-01 (a Monday) is week 1", () => {
    expect(isoWeekNumber("2024-01-01")).toBe(1)
  })

  test("26 weeks later is week 27", () => {
    expect(isoWeekNumber("2024-07-01")).toBe(27)
  })

  test("the last days of December can fall in week 1 of next year", () => {
    // 2025-12-29 is a Monday; its week contains 2026-01-01 (Thursday), so
    // it's ISO week 1 of 2026, not week 53 of 2025.
    expect(isoWeekNumber("2025-12-29")).toBe(1)
  })
})

describe("formatLoadDuration", () => {
  test("drops the zero part", () => {
    expect(formatLoadDuration(90)).toBe("1h 30m")
    expect(formatLoadDuration(60)).toBe("1h")
    expect(formatLoadDuration(45)).toBe("45m")
    expect(formatLoadDuration(0)).toBe("0m")
  })
})

describe("dayLoadHours", () => {
  test("sums each task's own duration, defaulting to 30 min when unset", () => {
    const tasks = [
      task({ due_date: TODAY, duration_minutes: 90 }),
      task({ due_date: TODAY, duration_minutes: 30 }),
      task({ due_date: TODAY, duration_minutes: undefined }),
      task({ due_date: "2026-12-25", duration_minutes: 120 }),
    ]
    // 90 + 30 + 30 (default) = 150 min = 2.5h; the other day's task doesn't count.
    expect(dayLoadHours(tasks, TODAY)).toBe(2.5)
  })
})

describe("monthGridDates", () => {
  test("returns every day of the month, padded to full Monday-first weeks", () => {
    const cells = monthGridDates("2026-12-15")
    expect(cells.length).toBeGreaterThan(0)
    expect(cells.length % 7).toBe(0)

    for (let day = 1; day <= 31; day++) {
      expect(cells).toContain(`2026-12-${String(day).padStart(2, "0")}`)
    }

    // Monday-first: the grid's first cell is always a Monday.
    expect(new Date(`${cells[0]}T00:00:00`).getDay()).toBe(1)

    // Contiguous, no gaps or repeats.
    for (let i = 1; i < cells.length; i++) {
      expect(shiftIsoDate(cells[i - 1], 1)).toBe(cells[i])
    }
  })

  test("pads a month that starts on Monday without an extra empty leading week", () => {
    // 2026-06-01 is a Monday (this file's TODAY, 2026-06-15, is one two
    // weeks later, also a Monday — see tests/today.spec.ts).
    const cells = monthGridDates("2026-06-01")
    expect(cells[0]).toBe("2026-06-01")
  })
})
