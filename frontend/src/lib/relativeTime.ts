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

/** "2h 14m" / "4m 05s" / "12s" until `isoDate`; "0s" once it has passed. */
export function formatCountdown(isoDate: string, now = new Date()): string {
  const totalSeconds = Math.max(
    0,
    Math.floor((new Date(isoDate).getTime() - now.getTime()) / 1000),
  )
  const days = Math.floor(totalSeconds / 86_400)
  const hours = Math.floor((totalSeconds % 86_400) / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60

  if (days > 0) return `${days}d ${hours}h`
  if (hours > 0) return `${hours}h ${minutes}m`
  if (minutes > 0) return `${minutes}m ${String(seconds).padStart(2, "0")}s`
  return `${seconds}s`
}
