// Every date, time and number in the app goes through this module, with a
// fixed en-GB locale (docs/design/ui-guidelines.md §9) — never the browser's
// own locale, so formatting never depends on the owner's device settings.
const LOCALE = "en-GB"

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 1000 * 60 * 60 * 24 * 365],
  ["month", 1000 * 60 * 60 * 24 * 30],
  ["day", 1000 * 60 * 60 * 24],
  ["hour", 1000 * 60 * 60],
  ["minute", 1000 * 60],
]

const relativeFormatter = new Intl.RelativeTimeFormat(LOCALE, {
  numeric: "auto",
})
// Weekday and day/month are formatted separately and joined with a literal
// space, rather than in one combined Intl.DateTimeFormat call: the ICU data
// bundled with the JS runtime decides whether a combined weekday+date format
// gets a comma ("Thu, 24 Dec") or not ("Thu 24 Dec"), and that has been seen
// to differ between a dev machine and CI — keeping every field in its own
// formatter avoids depending on that runtime-specific punctuation choice.
const weekdayLongFormatter = new Intl.DateTimeFormat(LOCALE, {
  weekday: "long",
})
const weekdayShortFormatter = new Intl.DateTimeFormat(LOCALE, {
  weekday: "short",
})
const dayMonthLongFormatter = new Intl.DateTimeFormat(LOCALE, {
  day: "numeric",
  month: "long",
})
const dayMonthShortFormatter = new Intl.DateTimeFormat(LOCALE, {
  day: "numeric",
  month: "short",
})
const timeFormatter = new Intl.DateTimeFormat(LOCALE, {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
})
const dateWithYearFormatter = new Intl.DateTimeFormat(LOCALE, {
  day: "numeric",
  month: "short",
  year: "numeric",
})
const monthYearFormatter = new Intl.DateTimeFormat(LOCALE, {
  month: "long",
  year: "numeric",
})
const numberFormatter = new Intl.NumberFormat(LOCALE)

/** "3 hours ago" / "in 2 days", falling back to "just now" under a minute. */
export function formatRelativeTime(isoDate: string, now = new Date()): string {
  const diffMs = new Date(isoDate).getTime() - now.getTime()

  for (const [unit, ms] of UNITS) {
    const value = diffMs / ms
    if (Math.abs(value) >= 1) {
      return relativeFormatter.format(Math.round(value), unit)
    }
  }
  return "just now"
}

/** "2h 14m" / "4m 05s" / "12s" for a number of seconds. */
export function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const days = Math.floor(seconds / 86_400)
  const hours = Math.floor((seconds % 86_400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60

  if (days > 0) return `${days}d ${hours}h`
  if (hours > 0) return `${hours}h ${minutes}m`
  if (minutes > 0) return `${minutes}m ${String(rest).padStart(2, "0")}s`
  return `${rest}s`
}

/** "Thursday 24 December" */
export function formatFullDate(date: Date | string): string {
  const d = typeof date === "string" ? new Date(date) : date
  return `${weekdayLongFormatter.format(d)} ${dayMonthLongFormatter.format(d)}`
}

/** "Thu 24 Dec" */
export function formatShortDate(date: Date | string): string {
  const d = typeof date === "string" ? new Date(date) : date
  return `${weekdayShortFormatter.format(d)} ${dayMonthShortFormatter.format(d)}`
}

/** "24 Dec" — no weekday, for a date range like Plan's "Week <n>" subline. */
export function formatDayMonth(date: Date | string): string {
  const d = typeof date === "string" ? new Date(date) : date
  return dayMonthShortFormatter.format(d)
}

/** "18:30" (24-hour) */
export function formatTime(date: Date | string): string {
  return timeFormatter.format(typeof date === "string" ? new Date(date) : date)
}

/** "9,412" (thousands separator) */
export function formatNumber(value: number): string {
  return numberFormatter.format(value)
}

/** "Thursday" */
export function formatWeekday(date: Date | string): string {
  return weekdayLongFormatter.format(
    typeof date === "string" ? new Date(date) : date,
  )
}

/** "Thu" */
export function formatWeekdayShort(date: Date | string): string {
  return weekdayShortFormatter.format(
    typeof date === "string" ? new Date(date) : date,
  )
}

/** "24 Dec 2026" */
export function formatDateWithYear(date: Date | string): string {
  return dateWithYearFormatter.format(
    typeof date === "string" ? new Date(date) : date,
  )
}

/** "December 2026" */
export function formatMonthYear(date: Date | string): string {
  return monthYearFormatter.format(
    typeof date === "string" ? new Date(date) : date,
  )
}
