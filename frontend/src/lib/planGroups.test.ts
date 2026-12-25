import { describe, expect, test } from "bun:test"
import type { TaskPublic } from "@/client"
import {
  completedThisWeek,
  groupTasksByDueDate,
  startOfWeek,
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
})
