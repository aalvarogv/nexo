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

export type ExtractedItemStatus = "pending" | "added" | "dismissed"

export type ExtractedTaskItem = {
  text: string
  status: ExtractedItemStatus
  taskId: string | null
  taskDueDate: string | null
}

export const DATE_KINDS = [
  "deadline",
  "event",
  "payment_due",
  "mentioned",
] as const
export type DateKind = (typeof DATE_KINDS)[number]

export const DATE_KIND_LABELS: Record<DateKind, string> = {
  deadline: "Deadline",
  event: "Event",
  payment_due: "Payment due",
  mentioned: "Mentioned",
}

export type ExtractedDateItem = {
  date: string
  kind: DateKind
  label: string
  status: ExtractedItemStatus
  taskId: string | null
  taskDueDate: string | null
}

function asStatus(value: unknown): ExtractedItemStatus {
  return value === "added" || value === "dismissed" ? value : "pending"
}

function asTaskId(value: unknown): string | null {
  return typeof value === "string" ? value : null
}

function asTaskDueDate(value: unknown): string | null {
  return typeof value === "string" ? value : null
}

function asDateKind(value: unknown): DateKind {
  return (DATE_KINDS as readonly unknown[]).includes(value)
    ? (value as DateKind)
    : "mentioned"
}

// `extracted` is a free-form JSON column: narrow it instead of trusting it.
// Rows stored before this feature shipped hold a bare string per item
// (just the task text, or the ISO date) — normalised here into the same
// shape as a freshly-stored, never-acted-on item.
export function normaliseExtractedTasks(value: unknown): ExtractedTaskItem[] {
  if (!Array.isArray(value)) return []
  return value.flatMap((item): ExtractedTaskItem[] => {
    if (typeof item === "string") {
      return item
        ? [{ text: item, status: "pending", taskId: null, taskDueDate: null }]
        : []
    }
    if (item && typeof item === "object" && "text" in item) {
      const obj = item as Record<string, unknown>
      if (typeof obj.text !== "string" || !obj.text) return []
      return [
        {
          text: obj.text,
          status: asStatus(obj.status),
          taskId: asTaskId(obj.task_id),
          taskDueDate: asTaskDueDate(obj.task_due_date),
        },
      ]
    }
    return []
  })
}

export function normaliseExtractedDates(value: unknown): ExtractedDateItem[] {
  if (!Array.isArray(value)) return []
  return value.flatMap((item): ExtractedDateItem[] => {
    if (typeof item === "string") {
      return item
        ? [
            {
              date: item,
              kind: "mentioned",
              label: item,
              status: "pending",
              taskId: null,
              taskDueDate: null,
            },
          ]
        : []
    }
    if (item && typeof item === "object" && "date" in item) {
      const obj = item as Record<string, unknown>
      if (typeof obj.date !== "string" || !obj.date) return []
      return [
        {
          date: obj.date,
          kind: asDateKind(obj.kind),
          label: typeof obj.label === "string" ? obj.label : obj.date,
          status: asStatus(obj.status),
          taskId: asTaskId(obj.task_id),
          taskDueDate: asTaskDueDate(obj.task_due_date),
        },
      ]
    }
    return []
  })
}

export function isPastDate(iso: string, today: Date): boolean {
  return iso < today.toISOString().slice(0, 10)
}

// Routing targets are data only for now (docs/agents/pat.md): the badge
// says who the mail is for, not that it was sent anywhere.
export const AGENT_NAMES: Record<string, string> = {
  florentino: "Florentino",
  casio: "Casio",
}

// `builtAgentSlugs` distinguishes a live agent from one not built yet
// (e.g. Casio): the message is never shown as delivered to an agent that
// doesn't exist (see InboxHero's "Held for X" wording).
export function routeLabel(
  routedTo: string | null | undefined,
  builtAgentSlugs: ReadonlySet<string>,
): string | null {
  if (!routedTo) return null
  const name = AGENT_NAMES[routedTo] ?? routedTo
  return builtAgentSlugs.has(routedTo)
    ? `For ${name}`
    : `Held for ${name} (not built yet)`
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

const REPLY_CATEGORIES = new Set(["important", "scheduling"])
const BULK_SENDER = /^(no-?reply|newsletter|news|marketing|promo|info|hello)@/i

// A message Pat's own rules (docs/agents/pat.md "Actions and autonomy")
// would normally draft a reply for, but that has none — most likely
// because Pat's draft-reply autonomy isn't at the approval level yet.
// Computed from already-public fields only: the body is never stored, so
// this can never be known for certain, only hinted at conservatively.
export function looksLikeItShouldHaveADraft(
  message: Pick<MailMessagePublic, "category" | "sender" | "draft_status">,
): boolean {
  if (message.draft_status) return false
  if (!REPLY_CATEGORIES.has(message.category)) return false
  const address = message.sender
    .match(/[\w.+-]+@[\w-]+\.[\w.-]+/)?.[0]
    ?.toLowerCase()
  return !(address && BULK_SENDER.test(address))
}
