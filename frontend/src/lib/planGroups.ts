import type { TaskPublic } from "@/client"
import { formatWeekday } from "@/lib/format"

/**
 * Formats a Date's own local calendar day as "YYYY-MM-DD". `toISOString()`
 * reads the UTC day instead, which silently shifts by a day in any
 * timezone ahead of UTC (including this project's own, Europe/Madrid) —
 * never use it for date-only values derived from local-time arithmetic.
 */
export function toLocalIsoDate(d: Date): string {
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, "0")
  const day = String(d.getDate()).padStart(2, "0")
  return `${year}-${month}-${day}`
}

/**
 * Whether `isoDate` ("YYYY-MM-DD") is a real calendar date — rejects a
 * shape-only match like "2026-13-40", which `new Date(...)` would otherwise
 * silently roll over (or turn into `Invalid Date`, whose `toLocalIsoDate`
 * reads back as the literal string "NaN-NaN-NaN").
 */
export function isValidIsoDate(isoDate: string): boolean {
  return toLocalIsoDate(new Date(`${isoDate}T00:00:00`)) === isoDate
}

/** Monday of the week containing `isoDate` ("YYYY-MM-DD"), as an ISO date string. */
export function startOfWeek(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00`)
  const day = d.getDay() // 0 = Sunday
  const diffToMonday = day === 0 ? -6 : 1 - day
  d.setDate(d.getDate() + diffToMonday)
  return toLocalIsoDate(d)
}

/** The seven ISO dates (Monday first) of the week containing `isoDate`. */
export function weekDates(isoDate: string): string[] {
  const monday = new Date(`${startOfWeek(isoDate)}T00:00:00`)
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday)
    d.setDate(d.getDate() + i)
    return toLocalIsoDate(d)
  })
}

/** The ISO 8601 week number (1-53) of the week containing `isoDate` — the
 * week with that year's first Thursday is week 1, so the last days of
 * December can fall in week 1 of the next year and vice versa. Used for
 * Plan's "Week <n>" subline. */
export function isoWeekNumber(isoDate: string): number {
  const date = new Date(`${isoDate}T00:00:00`)
  const dayNr = (date.getDay() + 6) % 7 // 0=Mon..6=Sun
  const thursday = new Date(date)
  thursday.setDate(date.getDate() - dayNr + 3)
  const firstThursday = new Date(thursday.getFullYear(), 0, 4)
  const firstDayNr = (firstThursday.getDay() + 6) % 7
  firstThursday.setDate(firstThursday.getDate() - firstDayNr + 3)
  return (
    1 +
    Math.round(
      (thursday.getTime() - firstThursday.getTime()) / (7 * 24 * 3600 * 1000),
    )
  )
}

/** `isoDate` shifted by `days` (negative goes back), as an ISO date string. */
export function shiftIsoDate(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00`)
  d.setDate(d.getDate() + days)
  return toLocalIsoDate(d)
}

/** The 1st of the calendar month containing `isoDate`. */
export function firstOfMonth(isoDate: string): string {
  return `${isoDate.slice(0, 7)}-01`
}

/** Monday-first weeks covering the calendar month containing `isoDate`,
 * padded with the adjoining months' days so every row has 7 cells — the
 * mini sidebar calendar and Plan's Month view share this. */
export function monthGridDates(isoDate: string): string[] {
  const first = new Date(`${firstOfMonth(isoDate)}T00:00:00`)
  const firstWeekday = first.getDay() === 0 ? 6 : first.getDay() - 1
  const start = new Date(first)
  start.setDate(start.getDate() - firstWeekday)

  const month = first.getMonth()
  const cells: string[] = []
  const cursor = new Date(start)
  // `start` is always on or before the 1st, so the target month isn't
  // reached until at least one cell is pushed — track that explicitly
  // rather than comparing `cursor`'s month to the target up front, which
  // can't tell "not there yet" (leading days, before the month) from
  // "already past it" (trailing days, after) and previously stopped the
  // loop before its first iteration.
  let reachedMonth = false
  while (true) {
    if (cursor.getMonth() === month) reachedMonth = true
    cells.push(toLocalIsoDate(cursor))
    cursor.setDate(cursor.getDate() + 1)
    if (reachedMonth && cursor.getMonth() !== month && cells.length % 7 === 0) {
      break
    }
    if (cells.length >= 42) break // 6 weeks, hard stop against an infinite loop
  }
  return cells
}

/** Every task due on exactly `isoDate`, done or not, due time first. */
export function tasksForDate(
  tasks: TaskPublic[],
  isoDate: string,
): TaskPublic[] {
  return tasks
    .filter((t) => t.due_date === isoDate)
    .sort((a, b) => (a.due_time ?? "").localeCompare(b.due_time ?? ""))
}

/** Incomplete tasks with no due date at all — the sidebar's "No date" list
 * and a drop target for drag-and-drop (dropping onto it clears due_date). */
export function tasksWithNoDate(tasks: TaskPublic[]): TaskPublic[] {
  return tasks.filter((t) => !t.due_date && !t.is_completed)
}

export const LOAD_WARNING_HOURS = 8

/** A day's estimated load in minutes, from each task's own
 * `duration_minutes` (default 30 min when nothing was parsed for it). */
export function dayLoadMinutes(tasks: TaskPublic[], isoDate: string): number {
  return tasksForDate(tasks, isoDate).reduce(
    (total, task) => total + (task.duration_minutes ?? 30),
    0,
  )
}

/** "<n>h <m>m" (dropping the zero part), for a day column's sticky header. */
export function formatLoadDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const mins = minutes % 60
  if (hours === 0) return `${mins}m`
  if (mins === 0) return `${hours}h`
  return `${hours}h ${mins}m`
}

/** A day's estimated load in hours, for the week grid's per-day load bar. */
export function dayLoadHours(tasks: TaskPublic[], isoDate: string): number {
  const minutes = dayLoadMinutes(tasks, isoDate)
  return minutes / 60
}

export interface TaskGroup {
  /** "Overdue" | "Today" | "Tomorrow" | a weekday name | "Later" | "No date" */
  label: string
  tasks: TaskPublic[]
}

/**
 * Buckets incomplete tasks by due date, relative to `todayIso`: Overdue,
 * Today, Tomorrow, the rest of this calendar week by weekday name, Later
 * (beyond this week), then No date. Completed tasks are never grouped here
 * — see completedThisWeek — so a task finished on an earlier day doesn't
 * linger in a date bucket forever (docs/design/ui-guidelines.md "never
 * invent" extends to never implying a done task is still outstanding).
 */
export function groupTasksByDueDate(
  tasks: TaskPublic[],
  todayIso: string,
): TaskGroup[] {
  // A task completed today still shows, struck through, in its own bucket —
  // same rule as Today's PlanCard — so completing it gives immediate
  // feedback in place. Once a day passes it moves to completedThisWeek
  // instead, so it doesn't linger in a date bucket forever.
  const pending = tasks.filter(
    (t) => !t.is_completed || t.completed_at?.slice(0, 10) === todayIso,
  )
  const week = weekDates(todayIso)
  const tomorrow = new Date(`${todayIso}T00:00:00`)
  tomorrow.setDate(tomorrow.getDate() + 1)
  const tomorrowIso = toLocalIsoDate(tomorrow)
  const weekEnd = week[6]

  const buckets = new Map<string, TaskPublic[]>()
  const order: string[] = []
  const push = (label: string, task: TaskPublic) => {
    if (!buckets.has(label)) {
      buckets.set(label, [])
      order.push(label)
    }
    buckets.get(label)?.push(task)
  }

  // Fixed label order regardless of which buckets end up empty, so the
  // weekday names appear Monday-first even if "Overdue" is empty.
  const fixedOrder = ["Overdue", "Today", "Tomorrow"]
  for (const date of week) {
    if (date > todayIso && date !== tomorrowIso) {
      fixedOrder.push(formatWeekday(`${date}T00:00:00`))
    }
  }
  fixedOrder.push("Later", "No date")

  const labelFor = (dueDate: string | null | undefined): string => {
    if (!dueDate) return "No date"
    if (dueDate < todayIso) return "Overdue"
    if (dueDate === todayIso) return "Today"
    if (dueDate === tomorrowIso) return "Tomorrow"
    if (dueDate <= weekEnd) {
      return formatWeekday(`${dueDate}T00:00:00`)
    }
    return "Later"
  }

  for (const task of pending) {
    push(labelFor(task.due_date), task)
  }

  return fixedOrder
    .filter((label) => buckets.has(label))
    .map((label) => ({ label, tasks: buckets.get(label) ?? [] }))
}

/**
 * Tasks completed in the 7 days up to, but not including, `todayIso` — a
 * task completed today is still in groupTasksByDueDate's own buckets, not
 * here, so it isn't shown twice.
 */
export function completedThisWeek(
  tasks: TaskPublic[],
  todayIso: string,
): TaskPublic[] {
  const weekAgo = new Date(`${todayIso}T00:00:00`)
  weekAgo.setDate(weekAgo.getDate() - 6)
  const weekAgoIso = toLocalIsoDate(weekAgo)
  return tasks.filter(
    (t) =>
      t.is_completed &&
      t.completed_at &&
      t.completed_at.slice(0, 10) >= weekAgoIso &&
      t.completed_at.slice(0, 10) !== todayIso,
  )
}

export interface WeekHeroStats {
  /** Tasks due in the summarised week (Monday-Sunday). */
  total: number
  done: number
  /** Incomplete tasks due before `todayIso`, any week — always relative to
   * the real today, even when `weekIso` points at a different week. */
  overdue: number
  /** Per-day due count for the 7 days of the summarised week, Monday first. */
  dueCountByDate: Record<string, number>
}

/**
 * Stats for the calendar week containing `weekIso` — pass a date outside
 * today's own week to summarise a different week (navigating the strip)
 * while `overdue` still counts against the real `todayIso`.
 */
export function weekHeroStats(
  tasks: TaskPublic[],
  weekIso: string,
  todayIso: string = weekIso,
): WeekHeroStats {
  const week = weekDates(weekIso)
  const weekSet = new Set(week)
  const dueThisWeek = tasks.filter((t) => t.due_date && weekSet.has(t.due_date))
  const dueCountByDate: Record<string, number> = {}
  for (const date of week) dueCountByDate[date] = 0
  for (const t of dueThisWeek) {
    if (t.due_date) dueCountByDate[t.due_date] += 1
  }
  return {
    total: dueThisWeek.length,
    done: dueThisWeek.filter((t) => t.is_completed).length,
    overdue: tasks.filter(
      (t) => !t.is_completed && t.due_date && t.due_date < todayIso,
    ).length,
    dueCountByDate,
  }
}
