import { keepPreviousData, useQuery } from "@tanstack/react-query"

import { AgentsService } from "@/client"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { SurfaceCard } from "@/components/ui/surface-card"
import { useBuiltAgentSlugs } from "@/hooks/useAgentBySlug"
import { formatRelativeTime } from "@/lib/format"
import { MAIL_CATEGORIES, routeLabel } from "@/lib/mailCategory"
import { cn } from "@/lib/utils"

const PAGE_SIZE = 50

interface InboxMailListProps {
  category: string | null
  onCategoryChange: (category: string | null) => void
  selectedId: string | undefined
  onSelect: (id: string) => void
}

export function InboxMailList({
  category,
  onCategoryChange,
  selectedId,
  onSelect,
}: InboxMailListProps) {
  const builtAgentSlugs = useBuiltAgentSlugs()
  const { data, isError, refetch } = useQuery({
    queryKey: ["agents", "pat", "mail", category],
    queryFn: async () =>
      (
        await AgentsService.readMail({
          query: { category: category ?? undefined, limit: PAGE_SIZE },
        })
      ).data,
    placeholderData: keepPreviousData,
  })

  return (
    <SurfaceCard className="flex-1 gap-3">
      <fieldset className="-m-1 flex min-w-0 gap-2 overflow-x-auto border-0 p-1">
        <legend className="sr-only">Filter by category</legend>
        {[null, ...MAIL_CATEGORIES].map((value) => (
          <button
            key={value ?? "all"}
            type="button"
            aria-pressed={category === value}
            onClick={() => onCategoryChange(value)}
            className={cn(
              "min-h-9 shrink-0 rounded-full px-3.5 text-[13px] font-medium capitalize",
              category === value
                ? "bg-rd-ink text-white"
                : "bg-rd-divider text-rd-ink",
            )}
          >
            {value ?? "All"}
          </button>
        ))}
      </fieldset>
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
      ) : data.data.length === 0 ? (
        <p className="py-6 text-sm text-rd-muted">
          {category ? `No ${category} mail.` : "No mail stored yet."}
        </p>
      ) : (
        <ul className="flex flex-col">
          {data.data.map((message) => (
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
                    <span
                      className={cn(
                        "min-w-0 truncate text-[14px]",
                        message.llm_status === "not_needed" ||
                          message.llm_status === "done"
                          ? "font-semibold text-rd-ink"
                          : "font-medium text-rd-ink",
                      )}
                    >
                      {message.sender}
                    </span>
                    <span className="shrink-0 text-xs text-rd-muted">
                      {formatRelativeTime(message.received_at)}
                    </span>
                  </div>
                  <p className="truncate text-[13px] text-rd-ink-2">
                    {message.summary}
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
                    {message.handled_at && (
                      <span className="rounded-full bg-rd-health-tint px-2.5 py-1 text-[11px] font-semibold text-rd-health-strong">
                        Handled
                      </span>
                    )}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
      {data && data.count > data.data.length && (
        <p className="text-xs text-rd-muted">
          Showing the latest {data.data.length} of {data.count}.
        </p>
      )}
    </SurfaceCard>
  )
}
