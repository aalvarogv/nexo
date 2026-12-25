import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import type { MailMessagePublic } from "@/client"
import { AgentsService } from "@/client"
import { CategoryBreakdown } from "@/components/Inbox/CategoryBreakdown"
import { InboxHero } from "@/components/Inbox/InboxHero"
import { InboxMailList } from "@/components/Inbox/InboxMailList"
import { MailPreview } from "@/components/Inbox/MailPreview"
import { useAgentBySlug } from "@/hooks/useAgentBySlug"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"

function mailStatsQueryOptions() {
  return {
    queryKey: ["agents", "pat", "mail", "stats"],
    queryFn: async () => (await AgentsService.readMailStats()).data,
  }
}

function Inbox() {
  const [category, setCategory] = useState<string | null>(null)
  const [selected, setSelected] = useState<MailMessagePublic | undefined>(
    undefined,
  )
  const pat = useAgentBySlug("pat")
  // usePendingApprovals(undefined) means "every agent" — only meaningful
  // once Pat's id has actually resolved, so until then this is 0, not
  // every agent's count.
  const { count: patPendingDrafts } = usePendingApprovals(pat?.id)
  const pendingDrafts = pat ? patPendingDrafts : 0
  const {
    data: stats,
    isPending: isStatsPending,
    isError: isStatsError,
    refetch: refetchStats,
  } = useQuery(mailStatsQueryOptions())

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Inbox</h1>
        <p className="text-muted-foreground">Mail sorted and drafted by Pat</p>
      </div>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        <div className="min-w-0 flex-1">
          <InboxHero
            pendingDrafts={pendingDrafts}
            totalMail={stats?.total ?? 0}
            routed={stats?.routed ?? {}}
            patAgentId={pat?.id}
            isPending={isStatsPending}
          />
        </div>
        <CategoryBreakdown
          byCategory={stats?.by_category ?? {}}
          selected={category}
          onSelect={setCategory}
          isPending={isStatsPending}
          isError={isStatsError}
          onRetry={refetchStats}
        />
      </div>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <InboxMailList
          category={category}
          onCategoryChange={setCategory}
          selectedId={selected?.id}
          onSelect={setSelected}
        />
        <div className="lg:w-[380px] lg:flex-none">
          <MailPreview message={selected} />
        </div>
      </div>
    </div>
  )
}

export const Route = createFileRoute("/_layout/inbox")({
  component: Inbox,
  head: () => ({ meta: [{ title: "Inbox - Nexo" }] }),
})
