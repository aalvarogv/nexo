import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"
import { z } from "zod"

import { AgentsService } from "@/client"
import { InboxMailList } from "@/components/Inbox/InboxMailList"
import {
  type MailFilter,
  MailFilterChips,
} from "@/components/Inbox/MailFilterChips"
import { MailPreview } from "@/components/Inbox/MailPreview"
import { PromotionsDigestCard } from "@/components/Inbox/PromotionsDigestCard"
import { TelegramAlertsCard } from "@/components/Inbox/TelegramAlertsCard"
import { VipSendersCard } from "@/components/Inbox/VipSendersCard"
import { OneScreenPage } from "@/components/Layout/OneScreenPage"
import { Skeleton } from "@/components/ui/skeleton"
import { useAgentBySlug } from "@/hooks/useAgentBySlug"
import { usePatAgent } from "@/hooks/usePatAgent"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"
import { MAIL_CATEGORIES } from "@/lib/mailCategory"

function mailStatsQueryOptions() {
  return {
    queryKey: ["agents", "pat", "mail", "stats"],
    queryFn: async () => (await AgentsService.readMailStats()).data,
  }
}

const filterSchema = z
  .enum(["vip", ...MAIL_CATEGORIES])
  .optional()
  .catch(undefined)

// Lets Plan's "From email" link open Inbox with that message preselected
// (`/inbox?mail=<id>`), and Today's VIP line jump straight to the VIP
// filter (`/inbox?filter=vip`); a bad/missing value just falls back to
// nothing selected/filtered.
const searchSchema = z.object({
  mail: z.string().uuid().optional().catch(undefined),
  filter: filterSchema,
})

function InboxSidebar() {
  const patAgent = usePatAgent()
  return (
    <div
      data-testid="inbox-sidebar"
      className="rd-scroll-thin flex min-h-0 flex-col gap-3 overflow-y-auto"
    >
      {patAgent ? (
        <VipSendersCard agent={patAgent} />
      ) : (
        <Skeleton className="h-40 rounded-3xl" />
      )}
      <PromotionsDigestCard />
      {patAgent ? (
        <TelegramAlertsCard agent={patAgent} />
      ) : (
        <Skeleton className="h-64 rounded-3xl" />
      )}
    </div>
  )
}

function InboxContent({
  filter,
  selectedId,
  onSelect,
}: {
  filter: MailFilter | null
  selectedId: string | undefined
  onSelect: (id: string) => void
}) {
  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 gap-3.5 desk:grid-cols-[32fr_40fr_28fr]">
      <InboxMailList
        filter={filter}
        selectedId={selectedId}
        onSelect={onSelect}
      />
      <div data-testid="mail-preview" className="min-h-0">
        <MailPreview messageId={selectedId} />
      </div>
      <InboxSidebar />
    </div>
  )
}

function Inbox() {
  const { mail, filter: filterFromSearch } = Route.useSearch()
  const navigate = Route.useNavigate()
  const [selectedId, setSelectedId] = useState<string | undefined>(mail)
  const filter = filterFromSearch ?? null
  const pat = useAgentBySlug("pat")
  // usePendingApprovals(undefined) means "every agent" — only meaningful
  // once Pat's id has actually resolved, so until then this is 0, not
  // every agent's count.
  const { count: patPendingDrafts } = usePendingApprovals(pat?.id)
  const pendingDrafts = pat ? patPendingDrafts : 0
  const { data: stats, isPending: isStatsPending } = useQuery(
    mailStatsQueryOptions(),
  )

  function setFilter(next: MailFilter | null) {
    navigate({ search: (prev) => ({ ...prev, filter: next ?? undefined }) })
  }

  return (
    <OneScreenPage
      title="Inbox"
      subline={
        isStatsPending
          ? "Loading…"
          : `${stats?.total ?? 0} email${stats?.total === 1 ? "" : "s"} stored` +
            (pendingDrafts > 0
              ? ` · ${pendingDrafts} draft${pendingDrafts === 1 ? "" : "s"} waiting for review`
              : "")
      }
      gridClassName="desk:grid-rows-[auto_minmax(0,1fr)]"
    >
      <MailFilterChips
        selected={filter}
        onSelect={setFilter}
        total={stats?.total ?? 0}
        byCategory={stats?.by_category ?? {}}
        vipCount={stats?.vip_count ?? 0}
      />
      <InboxContent
        filter={filter}
        selectedId={selectedId}
        onSelect={setSelectedId}
      />
    </OneScreenPage>
  )
}

export const Route = createFileRoute("/_layout/inbox")({
  component: Inbox,
  validateSearch: searchSchema,
  head: () => ({ meta: [{ title: "Inbox - Nexo" }] }),
})
