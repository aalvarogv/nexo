import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { Check, Star } from "lucide-react"
import { useMemo } from "react"

import { AgentsService } from "@/client"
import type { MailFilter } from "@/components/Inbox/MailFilterChips"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { useBuiltAgentSlugs } from "@/hooks/useAgentBySlug"
import { usePatAgent } from "@/hooks/usePatAgent"
import { formatRelativeTime } from "@/lib/format"
import {
  configSenderList,
  isVipSender,
  normaliseExtractedDates,
  normaliseExtractedTasks,
  routeLabel,
} from "@/lib/mailCategory"
import { cn } from "@/lib/utils"

const PAGE_SIZE = 50

interface InboxMailListProps {
  filter: MailFilter | null
  selectedId: string | undefined
  onSelect: (id: string) => void
}

// A row's own "Task · <date>"/no-date chip, from whether any extracted
// item on it was already added to Plan — the same state
// ExtractedItemActions shows in the detail panel, just a yes/no here.
function hasLinkedTask(extracted: unknown): boolean {
  if (typeof extracted !== "object" || extracted === null) return false
  const record = extracted as Record<string, unknown>
  return (
    normaliseExtractedTasks(record.tasks).some((t) => t.status === "added") ||
    normaliseExtractedDates(record.dates).some((d) => d.status === "added")
  )
}

export function InboxMailList({
  filter,
  selectedId,
  onSelect,
}: InboxMailListProps) {
  const builtAgentSlugs = useBuiltAgentSlugs()
  const patAgent = usePatAgent()
  const vipSenders = useMemo(
    () => new Set(configSenderList(patAgent?.config.vip_senders)),
    [patAgent],
  )
  const category = filter === "vip" ? undefined : filter
  const { data, isError, refetch } = useQuery({
    queryKey: ["agents", "pat", "mail", category ?? "all"],
    queryFn: async () =>
      (
        await AgentsService.readMail({
          query: { category, limit: PAGE_SIZE },
        })
      ).data,
    placeholderData: keepPreviousData,
  })

  // VIP mail always sorts first (docs/design/ui-review-decisions.md
  // "Inbox"), newest-first within each group either way.
  const rows = useMemo(() => {
    const all = data?.data ?? []
    const scoped =
      filter === "vip"
        ? all.filter((m) => isVipSender(m.sender, vipSenders))
        : all
    return [...scoped].sort((a, b) => {
      const vipDiff =
        Number(isVipSender(b.sender, vipSenders)) -
        Number(isVipSender(a.sender, vipSenders))
      return vipDiff !== 0 ? vipDiff : 0
    })
  }, [data, filter, vipSenders])

  return (
    <div
      data-testid="inbox-mail-list"
      className="rd-scroll-thin flex min-h-0 flex-1 flex-col overflow-y-auto rounded-3xl bg-rd-surface p-3"
    >
      {data === undefined && isError ? (
        <div className="flex items-center gap-3 py-6 text-sm text-rd-muted">
          <span>Couldn't load mail.</span>
          <button
            type="button"
            onClick={() => refetch()}
            className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      ) : data === undefined ? (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 4 }, (_, i) => (
            <div
              key={i}
              className="h-20 animate-pulse rounded-2xl bg-rd-divider"
            />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <p className="py-6 text-sm text-rd-muted">
          {filter ? `No ${filter} mail.` : "No mail stored yet."}
        </p>
      ) : (
        <ul className="flex flex-col">
          {rows.map((message) => {
            const isVip = isVipSender(message.sender, vipSenders)
            return (
              <li
                key={message.id}
                className="border-t border-rd-divider first:border-t-0"
              >
                <button
                  type="button"
                  data-testid="mail-row"
                  onClick={() => onSelect(message.id)}
                  aria-current={selectedId === message.id ? "true" : undefined}
                  className={cn(
                    "flex w-full items-start gap-3 rounded-2xl p-3 text-left",
                    selectedId === message.id && "bg-rd-inbox-tint",
                  )}
                >
                  <AgentAvatar name={message.sender} section="inbox" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="min-w-0 truncate text-[14px] font-semibold text-rd-ink">
                        {isVip && (
                          <Star
                            role="img"
                            aria-label="VIP sender"
                            className="mr-1 inline size-3.5 fill-current"
                          />
                        )}
                        {message.sender}
                      </span>
                      <span className="shrink-0 text-xs text-rd-muted">
                        {formatRelativeTime(message.received_at)}
                      </span>
                    </div>
                    <p className="truncate text-[13px] text-rd-ink-2">
                      {message.subject || message.summary}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      <span className="rounded-full bg-rd-divider px-2.5 py-1 text-[11px] font-semibold capitalize text-rd-ink">
                        {message.category}
                      </span>
                      {routeLabel(message.routed_to, builtAgentSlugs) && (
                        <span className="rounded-full bg-rd-divider px-2.5 py-1 text-[11px] font-semibold text-rd-ink">
                          {routeLabel(message.routed_to, builtAgentSlugs)}
                        </span>
                      )}
                      {hasLinkedTask(message.extracted) && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-rd-plan-tint px-2.5 py-1 text-[11px] font-semibold text-rd-plan-strong">
                          <Check aria-hidden="true" className="size-3" /> Task
                        </span>
                      )}
                      {message.handled_at && (
                        <span className="rounded-full bg-rd-health-tint px-2.5 py-1 text-[11px] font-semibold text-rd-health-strong">
                          Handled
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {data && data.count > data.data.length && filter !== "vip" && (
        <p className="shrink-0 pt-2 text-xs text-rd-muted">
          Showing the latest {data.data.length} of {data.count}.
        </p>
      )}
    </div>
  )
}
