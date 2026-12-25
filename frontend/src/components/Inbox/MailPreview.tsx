import { Link } from "@tanstack/react-router"

import type { MailMessagePublic } from "@/client"
import { SurfaceCard } from "@/components/ui/surface-card"
import { formatFullDate, formatTime } from "@/lib/format"
import { asStrings, draftLabel, reviewLabel } from "@/lib/mailCategory"

interface MailPreviewProps {
  message: MailMessagePublic | undefined
}

export function MailPreview({ message }: MailPreviewProps) {
  if (!message) {
    return (
      <SurfaceCard className="hidden lg:flex">
        <p className="text-sm text-rd-muted">Select an email to see it here.</p>
      </SurfaceCard>
    )
  }

  const dates = asStrings(message.extracted.dates)
  const tasks = asStrings(message.extracted.tasks)
  const review = reviewLabel(message)
  const draft = draftLabel(message.draft_status)

  return (
    <SurfaceCard className="gap-4 lg:flex">
      <div>
        <div className="text-base font-bold text-rd-ink [overflow-wrap:anywhere]">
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
      <div>
        <div className="mb-1.5 text-xs font-semibold text-rd-muted">
          SUMMARY
        </div>
        <p className="text-sm leading-[1.45] text-rd-ink-2 [overflow-wrap:anywhere]">
          {message.summary}
        </p>
      </div>
      {(dates.length > 0 || tasks.length > 0) && (
        <div>
          <div className="mb-1.5 text-xs font-semibold text-rd-muted">
            FOUND IN THIS EMAIL
          </div>
          <ul className="flex flex-col gap-1.5">
            {dates.map((date) => (
              <li
                key={date}
                className="rounded-lg bg-rd-plan-tint px-3 py-2 text-[13px] font-semibold text-rd-plan-strong"
              >
                {date}
              </li>
            ))}
            {tasks.map((task) => (
              <li
                key={task}
                className="rounded-lg bg-rd-work-tint px-3 py-2 text-[13px] font-semibold text-rd-work-strong"
              >
                {task}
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
    </SurfaceCard>
  )
}
