// See docs/design/ui-guidelines.md "Applications". Status colours reuse
// domain tokens; the badge always carries the status name as text.
export const APPLICATION_STATUSES = [
  "saved",
  "applied",
  "interview",
  "offer",
  "rejected",
  "ghosted",
] as const

export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number]

const statusClasses: Record<ApplicationStatus, string> = {
  saved: "border-domain-system text-domain-system",
  applied: "border-domain-agenda text-domain-agenda",
  interview: "border-domain-tasks text-domain-tasks",
  offer: "border-domain-habits text-domain-habits",
  rejected: "border-domain-business text-domain-business",
  ghosted: "border-domain-system text-domain-system",
}

export function statusClass(status: string): string {
  return statusClasses[status as ApplicationStatus] ?? statusClasses.saved
}

export function isApplicationStatus(value: string): value is ApplicationStatus {
  return (APPLICATION_STATUSES as readonly string[]).includes(value)
}

export function responseRateLabel(rate: number | null | undefined): string {
  if (rate === null || rate === undefined) return "No applications sent yet"
  return `${Math.round(rate * 100)}% response rate`
}

// Score bands match the eval set's (low < 40 ≤ mid < 70 ≤ high).
export function scoreBand(score: number): "high" | "mid" | "low" {
  if (score >= 70) return "high"
  if (score >= 40) return "mid"
  return "low"
}

// Only http(s) links are ever rendered as an href (the backend checks too).
export function safeHref(link: string | null | undefined): string | undefined {
  if (!link) return undefined
  return /^https?:\/\//i.test(link) ? link : undefined
}
