import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Star } from "lucide-react"
import { useState } from "react"

import type { MailMessagePublic } from "@/client"
import { AgentsService } from "@/client"
import { ExtractedItemActions } from "@/components/Inbox/ExtractedItemActions"
import { LinkedTaskBlock } from "@/components/Inbox/LinkedTaskBlock"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { SurfaceCard } from "@/components/ui/surface-card"
import { useBuiltAgentSlugs } from "@/hooks/useAgentBySlug"
import { usePatAgent } from "@/hooks/usePatAgent"
import { useRequestDraftReply } from "@/hooks/useRequestDraftReply"
import { formatFullDate, formatShortDate, formatTime } from "@/lib/format"
import {
  canRequestDraft,
  configSenderList,
  DATE_KIND_LABELS,
  draftLabel,
  isPastDate,
  isVipSender,
  normaliseExtractedDates,
  normaliseExtractedTasks,
  reviewLabel,
  routeLabel,
} from "@/lib/mailCategory"

interface MailPreviewProps {
  messageId: string | undefined
}

const ACTIONABLE_DATE_KINDS = new Set(["deadline", "event", "payment_due"])

// "Draft a reply": collapsed to one button until clicked, since most mail
// never needs one (docs/design/ui-review-decisions.md "Inbox").
function DraftReplyAction({ message }: { message: MailMessagePublic }) {
  const [open, setOpen] = useState(false)
  const [instruction, setInstruction] = useState("")
  const request = useRequestDraftReply(message.id)

  if (!canRequestDraft(message)) return null
  if (!open) {
    return (
      <Button
        type="button"
        size="sm"
        variant="outline"
        onClick={() => setOpen(true)}
      >
        Draft a reply
      </Button>
    )
  }
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        request.mutate(instruction, { onSuccess: () => setOpen(false) })
      }}
    >
      <Input
        value={instruction}
        onChange={(event) => setInstruction(event.target.value)}
        aria-label="Instruction for the draft (optional)"
        placeholder="Optional: tell it what to say"
        maxLength={500}
      />
      <div className="flex gap-2">
        <LoadingButton type="submit" size="sm" loading={request.isPending}>
          Draft
        </LoadingButton>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={request.isPending}
          onClick={() => setOpen(false)}
        >
          Cancel
        </Button>
      </div>
    </form>
  )
}

export function MailPreview({ messageId }: MailPreviewProps) {
  const builtAgentSlugs = useBuiltAgentSlugs()
  const patAgent = usePatAgent()
  const vipSenders = new Set(configSenderList(patAgent?.config.vip_senders))
  const { data: message } = useQuery({
    // Keyed by id, not the list's own filters: `useResolveExtractedItem`
    // writes the fresh row straight into this same cache entry on
    // "Add to Plan"/"Dismiss", so the preview updates with no refetch lag.
    queryKey: ["agents", "pat", "mail", "detail", messageId ?? "none"],
    queryFn: async () =>
      (
        await AgentsService.readMailMessage({
          path: { mail_id: messageId as string },
        })
      ).data,
    enabled: messageId !== undefined,
  })

  if (!messageId || !message) {
    return (
      <SurfaceCard className="hidden lg:flex">
        <p className="text-sm text-rd-muted">Select an email to see it here.</p>
      </SurfaceCard>
    )
  }

  const today = new Date()
  const dates = normaliseExtractedDates(message.extracted.dates)
  const tasks = normaliseExtractedTasks(message.extracted.tasks)
  const review = reviewLabel(message)
  const draft = draftLabel(message.draft_status)
  const route = routeLabel(message.routed_to, builtAgentSlugs)

  const isVip = isVipSender(message.sender, vipSenders)

  return (
    <SurfaceCard className="gap-4 lg:flex">
      <div>
        <div className="text-base font-bold text-rd-ink [overflow-wrap:anywhere]">
          {isVip && (
            <Star
              role="img"
              aria-label="VIP sender"
              className="mr-1 inline size-3.5 fill-current"
            />
          )}
          {message.sender}
        </div>
        <div className="text-xs text-rd-muted">
          {formatFullDate(message.received_at)} ·{" "}
          {formatTime(message.received_at)}
        </div>
      </div>
      {message.subject && (
        <div className="text-[15px] font-bold text-rd-ink [overflow-wrap:anywhere]">
          {message.subject}
        </div>
      )}
      {dates.length === 0 && tasks.length === 0 && (
        <LinkedTaskBlock message={message} />
      )}
      <div>
        <div className="mb-1.5 text-xs font-semibold text-rd-muted">
          SUMMARY
        </div>
        <p className="text-sm leading-[1.45] text-rd-ink-2 [overflow-wrap:anywhere]">
          {message.summary}
        </p>
      </div>
      {route && (
        <span className="inline-flex h-8 w-fit items-center rounded-full bg-rd-divider px-3 text-xs font-semibold text-rd-ink">
          {route}
        </span>
      )}
      {(dates.length > 0 || tasks.length > 0) && (
        <div>
          <div className="mb-1.5 text-xs font-semibold text-rd-muted">
            FOUND IN THIS EMAIL
          </div>
          <ul className="flex flex-col gap-2">
            {dates.map((item, index) => {
              const past = isPastDate(item.date, today)
              const actionable = !past && ACTIONABLE_DATE_KINDS.has(item.kind)
              return (
                <li
                  key={`date-${item.date}-${index}`}
                  className="flex flex-col gap-1.5 rounded-lg bg-rd-plan-tint px-3 py-2"
                >
                  <span className="text-[13px] font-semibold text-rd-plan-strong">
                    {DATE_KIND_LABELS[item.kind]} · {formatShortDate(item.date)}
                    {past && " (past)"}
                  </span>
                  <span className="text-xs text-rd-plan-strong/80">
                    {item.label}
                  </span>
                  {actionable && (
                    <ExtractedItemActions
                      mailId={message.id}
                      group="dates"
                      index={index}
                      status={item.status}
                      defaultTitle={item.label}
                      defaultDueDate={item.date}
                      itemLabel={item.label}
                      taskId={item.taskId}
                      taskDueDate={item.taskDueDate}
                    />
                  )}
                </li>
              )
            })}
            {tasks.map((item, index) => (
              <li
                key={`task-${index}`}
                className="flex flex-col gap-1.5 rounded-lg bg-rd-work-tint px-3 py-2"
              >
                <span className="text-[13px] font-semibold text-rd-work-strong">
                  {item.text}
                </span>
                <ExtractedItemActions
                  mailId={message.id}
                  group="tasks"
                  index={index}
                  status={item.status}
                  defaultTitle={item.text}
                  itemLabel={item.text}
                  taskId={item.taskId}
                  taskDueDate={item.taskDueDate}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
      {review && <p className="text-xs text-rd-muted">{review}</p>}
      {draft &&
        (message.draft_status === "pending" && message.draft_approval_id ? (
          <Link
            to="/agents/approvals"
            search={{ approval: message.draft_approval_id }}
            className="inline-flex h-11 items-center justify-center rounded-full bg-rd-inbox-accent px-5 text-sm font-semibold text-white"
          >
            Review draft
          </Link>
        ) : (
          <span className="inline-flex h-9 w-fit items-center rounded-full bg-rd-divider px-3.5 text-[13px] font-semibold text-rd-ink">
            {draft}
          </span>
        ))}
      <DraftReplyAction message={message} />
    </SurfaceCard>
  )
}
