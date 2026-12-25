import type { MailMessagePublic } from "@/client"

// See docs/design/ui-guidelines.md "Mail list".
export const MAIL_CATEGORIES = [
  "important",
  "admin",
  "promotions",
  "jobs",
  "scheduling",
  "travel",
  "other",
] as const

export type MailCategory = (typeof MAIL_CATEGORIES)[number]

const CONFIDENCE_THRESHOLD = 0.8

// What the owner needs to know about how a message was classified, or
// null when the deterministic rules were confident (nothing to flag).
export function reviewLabel(
  message: Pick<MailMessagePublic, "llm_status" | "confidence">,
): string | null {
  if (message.llm_status === "done") return "Reviewed by local model"
  if (message.confidence >= CONFIDENCE_THRESHOLD) return null
  if (message.llm_status === "failed") return "Low confidence · model failed"
  return "Low confidence · no model review"
}

// `extracted` is a free-form JSON column: narrow it instead of trusting it,
// and drop duplicates so values can serve as keys.
export function asStrings(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return [...new Set(value.filter((x): x is string => typeof x === "string"))]
}

// Routing targets are data only for now (docs/agents/pat.md): the badge
// says who the mail is for, not that it was sent anywhere.
export const AGENT_NAMES: Record<string, string> = {
  florentino: "Florentino",
  casio: "Casio",
}

export function routeLabel(routedTo: string | null | undefined): string | null {
  if (!routedTo) return null
  return `For ${AGENT_NAMES[routedTo] ?? routedTo}`
}

const DRAFT_LABELS: Record<string, string> = {
  pending: "Draft waiting for approval",
  approved: "Draft approved · not in Gmail yet",
  saved: "Draft saved in Gmail",
  rejected: "Draft rejected",
  expired: "Draft expired",
  failed: "Draft not saved",
}

export function draftLabel(status: string | null | undefined): string | null {
  if (!status) return null
  return DRAFT_LABELS[status] ?? `Draft ${status}`
}
