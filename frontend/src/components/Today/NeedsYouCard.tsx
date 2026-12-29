import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { ChevronDown } from "lucide-react"
import { Suspense, useState } from "react"

import type { ApprovalPublic, NotificationPublic } from "@/client"
import { AgentsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { Chip } from "@/components/ui/chip"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import {
  NOTIFICATIONS_QUERY_KEY,
  notificationsQueryOptions,
} from "@/hooks/useNotifications"
import {
  APPROVALS_QUERY_KEY,
  pendingApprovalsQueryOptions,
} from "@/hooks/usePendingApprovals"
import { formatRelativeTime } from "@/lib/format"
import { type AgentGroup, groupByAgent } from "@/lib/needsYouGroups"
import { handleError } from "@/utils"

function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

function DecisionRow({ approval }: { approval: ApprovalPublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") =>
      AgentsService.decideApprovalNow({
        path: { approval_id: approval.id },
        body: { decision },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-2.5 rounded-[18px] bg-white/10 p-3.5">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-white/70">Decision</span>
        <span className="text-white/60">
          Expires {formatRelativeTime(approval.expires_at)}
        </span>
      </div>
      <p className="text-sm leading-[1.45] text-white">
        {approval.payload_summary ?? approval.action_type}
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={decide.isPending}
          onClick={() => decide.mutate("approved")}
          className="h-9 rounded-full bg-white px-4 text-[13px] font-semibold text-rd-today-strong disabled:opacity-60"
        >
          Approve
        </button>
        <Link
          to="/agents/approvals"
          search={{ approval: approval.id }}
          className="flex h-9 items-center rounded-full bg-white/15 px-4 text-[13px] font-semibold text-white"
        >
          Edit
        </Link>
        <button
          type="button"
          disabled={decide.isPending}
          onClick={() => decide.mutate("rejected")}
          className="h-9 rounded-full px-3 text-[13px] text-white/70 disabled:opacity-60"
        >
          Reject
        </button>
      </div>
    </div>
  )
}

function NotificationRow({
  notification,
  onOpen,
}: {
  notification: NotificationPublic
  onOpen: () => void
}) {
  return (
    <div className="flex items-center gap-3 rounded-[18px] bg-white/10 p-3.5">
      <p className="flex-1 text-sm leading-[1.4] text-white/90">
        {notification.body}
      </p>
      <button
        type="button"
        onClick={onOpen}
        className="h-9 shrink-0 rounded-full bg-white/15 px-3.5 text-xs font-semibold text-white"
      >
        Open
      </button>
    </div>
  )
}

function AgentGroupRow({ group }: { group: AgentGroup }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [expanded, setExpanded] = useState(false)
  const markRead = useMutation({
    mutationFn: (notificationId: string) =>
      AgentsService.markNotificationRead({
        path: { notification_id: notificationId },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_QUERY_KEY })
    },
  })

  function openNotification(notification: NotificationPublic) {
    markRead.mutate(notification.id)
    if (notification.approval_id) {
      navigate({
        to: "/agents/approvals",
        search: { approval: notification.approval_id },
      })
    } else {
      navigate({ to: "/agents" })
    }
  }

  const total = group.approvals.length + group.notifications.length

  return (
    <div className="rounded-[20px] bg-white/5">
      <button
        type="button"
        onClick={() => setExpanded((value) => !value)}
        aria-expanded={expanded}
        className="flex min-h-[48px] w-full items-center gap-3 p-2.5 text-left"
      >
        <AgentAvatar name={group.agentName} section="agents" size="sm" />
        <span className="flex-1 text-sm font-semibold text-white">
          {group.agentName}
        </span>
        <span className="text-xs text-white/70">
          {group.approvals.length > 0
            ? `${group.approvals.length} decision${group.approvals.length === 1 ? "" : "s"}`
            : null}
          {group.approvals.length > 0 && group.notifications.length > 0
            ? " · "
            : null}
          {group.notifications.length > 0
            ? `${group.notifications.length} update${group.notifications.length === 1 ? "" : "s"}`
            : null}
        </span>
        <ChevronDown
          aria-hidden="true"
          className={`size-4 shrink-0 text-white/60 transition-transform ${expanded ? "rotate-180" : ""}`}
        />
      </button>
      {expanded ? (
        <div className="flex flex-col gap-2 px-2.5 pb-2.5">
          {group.approvals.map((approval) => (
            <DecisionRow key={approval.id} approval={approval} />
          ))}
          {group.notifications.map((notification) => (
            <NotificationRow
              key={notification.id}
              notification={notification}
              onOpen={() => openNotification(notification)}
            />
          ))}
        </div>
      ) : null}
      <span className="sr-only">
        {total} items from {group.agentName}
      </span>
    </div>
  )
}

function NeedsYouCardContent() {
  const { data: approvals } = useSuspenseQuery(pendingApprovalsQueryOptions())
  const { data: notifications } = useSuspenseQuery(notificationsQueryOptions())
  const { data: overview } = useSuspenseQuery(agentsOverviewQueryOptions())

  const nameFor = (agentId: string) =>
    overview.data.find((agent) => agent.id === agentId)?.name ?? "Agent"

  const groups = groupByAgent(approvals, notifications.data, nameFor)
  const totalCount = approvals.length + notifications.data.length

  return (
    <DarkSectionCard section="today">
      <DarkSectionCardHeader
        title="Needs you"
        trailing={
          totalCount > 0 ? (
            <Chip className="bg-white/15 text-white">{totalCount}</Chip>
          ) : undefined
        }
      />
      {groups.length === 0 ? (
        <p className="py-3 text-sm text-white/80">
          Nothing needs you right now.
        </p>
      ) : (
        <div className="flex flex-col gap-2">
          {groups.map((group) => (
            <AgentGroupRow key={group.agentId} group={group} />
          ))}
        </div>
      )}
    </DarkSectionCard>
  )
}

function NeedsYouCardFallback() {
  return <Skeleton className="h-40 rounded-3xl" />
}

/**
 * Today's compact strip of everything waiting on the owner: pending
 * approvals and each agent's recent notifications, grouped by agent and
 * collapsed until opened (docs/design/ui-review-decisions.md "Today").
 * Replaces the separate Decisions/Overnight cards.
 */
export function NeedsYouCard() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<NeedsYouCardFallback />}>
        <NeedsYouCardContent />
      </Suspense>
    </QueryErrorCard>
  )
}
