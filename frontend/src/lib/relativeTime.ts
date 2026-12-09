const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 1000 * 60 * 60 * 24 * 365],
  ["month", 1000 * 60 * 60 * 24 * 30],
  ["day", 1000 * 60 * 60 * 24],
  ["hour", 1000 * 60 * 60],
  ["minute", 1000 * 60],
]

const formatter = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" })

/** "3 hours ago" / "in 2 days", falling back to "just now" under a minute. */
export function formatRelativeTime(isoDate: string, now = new Date()): string {
  const diffMs = new Date(isoDate).getTime() - now.getTime()

  for (const [unit, ms] of UNITS) {
    const value = diffMs / ms
    if (Math.abs(value) >= 1) {
      return formatter.format(Math.round(value), unit)
    }
  }
  return "just now"
}
