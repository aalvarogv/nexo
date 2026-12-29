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
// doesn't exist (the "Held for X" wording below).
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
  drafting: "Drafting a reply…",
  pending: "Draft waiting for approval",
  approved: "Draft approved · not in Gmail yet",
  saved: "Draft saved in Gmail",
  rejected: "Draft rejected",
  expired: "Draft expired",
  failed: "Couldn't draft a reply",
}

export function draftLabel(status: string | null | undefined): string | null {
  if (!status) return null
  return DRAFT_LABELS[status] ?? `Draft ${status}`
}

// Drafting is on request only (the "Draft a reply" button): never offer it
// for promotions, nor while one is already in flight or waiting on a
// decision. Mirrors app.agents.pat.drafts.can_request_draft.
export function canRequestDraft(
  message: Pick<MailMessagePublic, "category" | "draft_status">,
): boolean {
  if (message.category === "promotions") return false
  return !["drafting", "pending", "approved"].includes(
    message.draft_status ?? "",
  )
}

// `agent.config`'s free-form entries (vip_senders, important_senders) are
// both a list of lower-cased strings, same shape as the backend accepts —
// shared parsing for both settings forms.
export function configSenderList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((s): s is string => typeof s === "string")
}

// Mirrors app.agents.pat.store.is_vip_sender. `sender` is already a bare
// lower-case address (classify.sender_for_storage never keeps a display
// name), so no address extraction is needed here.
export function isVipSender(
  sender: string,
  vipSenders: ReadonlySet<string>,
): boolean {
  if (vipSenders.size === 0) return false
  if (vipSenders.has(sender)) return true
  const parts = sender.split("@")
  const domain = parts[parts.length - 1]
  return domain !== undefined && vipSenders.has(`@${domain}`)
}
