import { formatShortDate } from "@/lib/format"
import { formatLoadDuration, toLocalIsoDate } from "@/lib/planGroups"

/** Monday-first, matching the backend's own app.models.WEEKDAY_CODES. */
const WEEKDAY_CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const
const MONTH_NAMES = [
  "jan",
  "feb",
  "mar",
  "apr",
  "may",
  "jun",
  "jul",
  "aug",
  "sep",
  "oct",
  "nov",
  "dec",
]
// Used only when a recurrence is triggered but neither "until" nor "for N
// days" bounds it — keeps a forgotten quick-add from running indefinitely.
export const DEFAULT_RECURRENCE_COUNT = 14

export interface ParsedRecurrence {
  frequency: "daily" | "weekly"
  /** Only for "weekly" — a subset of WEEKDAY_CODES, Monday first. */
  weekdays?: string[]
  endDate?: string
  endCount?: number
  /** True when endCount came from DEFAULT_RECURRENCE_COUNT, not the text. */
  defaultedEndCount?: boolean
}

export interface ParsedQuickAdd {
  title: string
  dueDate?: string
  dueTime?: string
  /** Parsed from "30m" / "1h" / "1h30m" syntax — undefined when nothing
   * matched, so the caller can fall back to the backend's own default
   * (docs/design/ui-review-decisions.md fix pass, "Plan"). */
  durationMinutes?: number
  recurrence?: ParsedRecurrence
}

function isValidIsoDate(isoDate: string): boolean {
  const d = new Date(`${isoDate}T00:00:00`)
  return toLocalIsoDate(d) === isoDate
}

/** Removes `match` (with its own surrounding whitespace) from `text`. */
function strip(text: string, match: RegExpMatchArray): string {
  const start = match.index ?? 0
  return text.slice(0, start) + text.slice(start + match[0].length)
}

/** Next date on/after `from` (inclusive) whose weekday is `weekdayIndex` (0=mon..6=sun). */
function nextWeekday(from: Date, weekdayIndex: number): Date {
  const jsWeekday = (from.getDay() + 6) % 7 // JS: 0=Sun..6=Sat -> 0=Mon..6=Sun
  const delta = (weekdayIndex - jsWeekday + 7) % 7
  const result = new Date(from)
  result.setDate(result.getDate() + delta)
  return result
}

/** The day+month closest in the future to `from` (this year, or next if already past). */
function resolveDayMonth(
  day: number,
  monthIndex: number,
  from: Date,
): string | null {
  const thisYear = new Date(from.getFullYear(), monthIndex, day)
  if (thisYear.getMonth() !== monthIndex || thisYear.getDate() !== day)
    return null // invalid, e.g. 31 Feb
  const fromIso = toLocalIsoDate(from)
  const candidate =
    toLocalIsoDate(thisYear) >= fromIso
      ? thisYear
      : new Date(from.getFullYear() + 1, monthIndex, day)
  return toLocalIsoDate(candidate)
}

/**
 * Deterministic parser for Plan's quick-add box and Today's Capture card —
 * no LLM, no ambiguity beyond what's documented in
 * docs/design/ui-guidelines.md's "Quick add" section. Recognises, in this
 * order (each removed from the text once matched, so later steps never
 * re-match the same words):
 *
 * 1. A recurrence trigger — "every day", or two or more weekday
 *    abbreviations (mon/tue/wed/thu/fri/sat/sun, or their full names).
 * 2. If (1) matched: an "until <day> <month>" end date, or a "for <N>
 *    days" end count — whichever is missing when neither is present
 *    defaults to DEFAULT_RECURRENCE_COUNT.
 * 3. A time: "16:00" (24h) or "4pm"/"4:30pm" (12h).
 * 4. A "<day> <month>" date (e.g. "24 dec") — the series' start date when
 *    a recurrence was triggered, otherwise the task's own due date.
 * 5. "today" / "tomorrow" (only when (4) didn't already set a date).
 * 6. A single leftover weekday — the next occurrence on or after today,
 *    today itself if today already matches — only when (1) wasn't a
 *    weekly trigger (a lone weekday is a date there, not a second
 *    recurrence rule).
 *
 * Whatever text is left once every match above is stripped, trimmed and
 * collapsed, is the title.
 */
export function parseQuickAdd(input: string, today: Date): ParsedQuickAdd {
  let text = input
  const todayIso = toLocalIsoDate(today)

  // 1. Recurrence trigger.
  let recurrence: ParsedRecurrence | undefined
  const dailyMatch = text.match(/\bevery\s+day\b/i)
  if (dailyMatch) {
    recurrence = { frequency: "daily" }
    text = strip(text, dailyMatch)
  } else {
    const weekdayRe = /\b(mon|tue|wed|thu|fri|sat|sun)(?:day)?\b/gi
    const matches = [...text.matchAll(weekdayRe)]
    const distinct = new Set(matches.map((m) => m[1].toLowerCase()))
    if (distinct.size >= 2) {
      // Highest index first, so removing one match never shifts the
      // start index of a match still to be removed.
      for (const m of [...matches].reverse()) text = strip(text, m)
      recurrence = {
        frequency: "weekly",
        weekdays: WEEKDAY_CODES.filter((code) => distinct.has(code)),
      }
    }
  }

  // 2. Recurrence end bound, only meaningful once (1) triggered.
  if (recurrence) {
    const untilMatch = text.match(
      /\buntil\s+(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)\b/i,
    )
    const forMatch = text.match(/\bfor\s+(\d+)\s+days?\b/i)
    if (untilMatch) {
      const monthIndex = MONTH_NAMES.indexOf(
        untilMatch[2].slice(0, 3).toLowerCase(),
      )
      if (monthIndex !== -1) {
        const endDate = resolveDayMonth(
          Number(untilMatch[1]),
          monthIndex,
          today,
        )
        if (endDate) {
          recurrence.endDate = endDate
          text = strip(text, untilMatch)
        }
      }
    } else if (forMatch) {
      recurrence.endCount = Number(forMatch[1])
      text = strip(text, forMatch)
    } else {
      recurrence.endCount = DEFAULT_RECURRENCE_COUNT
      recurrence.defaultedEndCount = true
    }
  }

  // 3. Time.
  let dueTime: string | undefined
  const time24 = text.match(/\b([01]?\d|2[0-3]):([0-5]\d)\b/)
  const time12 = text.match(/\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b/i)
  if (time24) {
    dueTime = `${time24[1].padStart(2, "0")}:${time24[2]}`
    text = strip(text, time24)
  } else if (time12) {
    let hour = Number(time12[1]) % 12
    if (time12[3].toLowerCase() === "pm") hour += 12
    dueTime = `${String(hour).padStart(2, "0")}:${time12[2] ?? "00"}`
    text = strip(text, time12)
  }

  // 3b. Duration — "1h", "30m", "1h30m" (combined hours always come with
  // "h"; a bare number of minutes never implies hours).
  let durationMinutes: number | undefined
  const hourMatch = text.match(
    /\b(\d{1,2})\s*h(?:ours?|rs?)?(?:\s*(\d{1,2})\s*m(?:in(?:utes?)?)?)?\b/i,
  )
  if (hourMatch) {
    const extraMinutes = hourMatch[2] ? Number(hourMatch[2]) : 0
    durationMinutes = Number(hourMatch[1]) * 60 + extraMinutes
    text = strip(text, hourMatch)
  } else {
    const minuteMatch = text.match(/\b(\d{1,3})\s*m(?:in(?:utes?)?)?\b/i)
    if (minuteMatch) {
      durationMinutes = Number(minuteMatch[1])
      text = strip(text, minuteMatch)
    }
  }

  // 4. "<day> <month>" date.
  let dueDate: string | undefined
  const dayMonthMatch = text.match(
    /\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,})\b/i,
  )
  if (dayMonthMatch) {
    const monthIndex = MONTH_NAMES.indexOf(
      dayMonthMatch[2].slice(0, 3).toLowerCase(),
    )
    if (monthIndex !== -1) {
      const resolved = resolveDayMonth(
        Number(dayMonthMatch[1]),
        monthIndex,
        today,
      )
      if (resolved) {
        dueDate = resolved
        text = strip(text, dayMonthMatch)
      }
    }
  }

  // 5. "today" / "tomorrow".
  if (!dueDate) {
    const tomorrowMatch = text.match(/\b(tomorrow|tmrw)\b/i)
    const todayMatch = text.match(/\btoday\b/i)
    if (tomorrowMatch) {
      const tomorrow = new Date(today)
      tomorrow.setDate(tomorrow.getDate() + 1)
      dueDate = toLocalIsoDate(tomorrow)
      text = strip(text, tomorrowMatch)
    } else if (todayMatch) {
      dueDate = todayIso
      text = strip(text, todayMatch)
    }
  }

  // 6. A single leftover weekday, only when (1) wasn't a weekly trigger.
  if (!dueDate && recurrence?.frequency !== "weekly") {
    const weekdayMatch = text.match(
      /\b(mon|tue|wed|thu|fri|sat|sun)(?:day)?\b/i,
    )
    if (weekdayMatch) {
      const index = WEEKDAY_CODES.indexOf(
        weekdayMatch[1].toLowerCase() as (typeof WEEKDAY_CODES)[number],
      )
      dueDate = toLocalIsoDate(nextWeekday(today, index))
      text = strip(text, weekdayMatch)
    }
  }

  // A recurrence always needs a start date to generate from: the first
  // matching weekday on/after today for "weekly" (today itself only if it
  // already matches), today itself for "daily" (every day matches).
  if (recurrence && !dueDate) {
    if (recurrence.frequency === "weekly" && recurrence.weekdays) {
      const indices = recurrence.weekdays.map((code) =>
        WEEKDAY_CODES.indexOf(code as (typeof WEEKDAY_CODES)[number]),
      )
      const deltas = indices.map(
        (index) => (index - ((today.getDay() + 6) % 7) + 7) % 7,
      )
      const start = new Date(today)
      start.setDate(start.getDate() + Math.min(...deltas))
      dueDate = toLocalIsoDate(start)
    } else {
      dueDate = todayIso
    }
  }

  const title = text.replace(/\s{2,}/g, " ").replace(/^[,\s]+|[,\s]+$/g, "")

  return {
    title,
    dueDate: dueDate && isValidIsoDate(dueDate) ? dueDate : undefined,
    dueTime,
    durationMinutes,
    recurrence,
  }
}

/** "Today" / "Tomorrow" / a short date — also used to build the Add bar's
 * own "Nexo understood" date chip (docs/design/ui-review-decisions.md fix
 * pass, "Plan"). */
export function describeDate(isoDate: string, todayIso: string): string {
  if (isoDate === todayIso) return "Today"
  const tomorrow = new Date(`${todayIso}T00:00:00`)
  tomorrow.setDate(tomorrow.getDate() + 1)
  if (isoDate === toLocalIsoDate(tomorrow)) return "Tomorrow"
  return formatShortDate(`${isoDate}T00:00:00`)
}

/** Also used to build the Add bar's "Nexo understood" recurrence chip
 * (docs/design/ui-review-decisions.md fix pass, "Plan"). */
export function describeRecurrence(recurrence: ParsedRecurrence): string {
  const pattern =
    recurrence.frequency === "daily"
      ? "every day"
      : (recurrence.weekdays ?? [])
          .map((w) => w[0].toUpperCase() + w.slice(1))
          .join("/")
  if (recurrence.endDate) {
    return `${pattern}, until ${formatShortDate(`${recurrence.endDate}T00:00:00`)}`
  }
  const times = recurrence.defaultedEndCount
    ? `${recurrence.endCount} times (default)`
    : `${recurrence.endCount} times`
  return `${pattern}, ${times}`
}

/** A one-line human preview of what parseQuickAdd would create. */
export function describeParsedQuickAdd(
  parsed: ParsedQuickAdd,
  todayIso: string,
): string {
  const parts: string[] = []
  if (parsed.dueDate) parts.push(describeDate(parsed.dueDate, todayIso))
  if (parsed.dueTime) parts.push(parsed.dueTime)
  if (parsed.durationMinutes)
    parts.push(formatLoadDuration(parsed.durationMinutes))
  if (parsed.recurrence) parts.push(describeRecurrence(parsed.recurrence))
  return parts.join(" · ")
}
