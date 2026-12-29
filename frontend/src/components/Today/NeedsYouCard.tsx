import * as DropdownMenuPrimitive from "@radix-ui/react-dropdown-menu"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { Star } from "lucide-react"
import { Suspense } from "react"

import type { ApprovalPublic, NotificationPublic } from "@/client"
import { AgentsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { DarkSectionCard } from "@/components/ui/dark-section-card"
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
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

function vipUnhandledMailQueryOptions() {
  return {
    queryKey: ["agents", "pat", "mail", "vip-unhandled"],
    queryFn: async () => (await AgentsService.readVipUnhandledMail()).data,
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

/** One agent's chip in the strip — opens its approvals/notifications in a
 * floating panel (a portal, so it never grows the one-line strip). */
function AgentChip({ group }: { group: AgentGroup }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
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
    <DropdownMenuPrimitive.Root>
      <DropdownMenuPrimitive.Trigger asChild>
        <button
          type="button"
          aria-label={`${group.agentName}, ${total} update${total === 1 ? "" : "s"}`}
          className="flex h-9 shrink-0 items-center gap-2 rounded-full bg-white/10 pr-3.5 pl-1.5 text-[13px] font-medium text-white data-[state=open]:bg-white/20"
        >
          <AgentAvatar name={group.agentName} section="agents" size="sm" />
          <span aria-hidden="true">{group.agentName}</span>
          <span
            aria-hidden="true"
            className="rounded-full bg-white/20 px-1.5 text-[11px] font-semibold"
          >
            {total}
          </span>
        </button>
      </DropdownMenuPrimitive.Trigger>
      <DropdownMenuPrimitive.Portal>
        <DropdownMenuPrimitive.Content
          align="start"
          sideOffset={8}
          className="z-50 flex w-80 max-h-[70vh] flex-col gap-2 overflow-y-auto rounded-[20px] bg-rd-ink p-3 shadow-lg"
        >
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
        </DropdownMenuPrimitive.Content>
      </DropdownMenuPrimitive.Portal>
    </DropdownMenuPrimitive.Root>
  )
}

function NeedsYouCardContent() {
  const { data: approvals } = useSuspenseQuery(pendingApprovalsQueryOptions())
  const { data: notifications } = useSuspenseQuery(notificationsQueryOptions())
  const { data: overview } = useSuspenseQuery(agentsOverviewQueryOptions())
  const { data: vipMail } = useSuspenseQuery(vipUnhandledMailQueryOptions())

  const nameFor = (agentId: string) =>
    overview.data.find((agent) => agent.id === agentId)?.name ?? "Agent"

  const groups = groupByAgent(approvals, notifications.data, nameFor)
  const nothingWaiting =
    approvals.length === 0 && groups.length === 0 && vipMail.length === 0

  return (
    <DarkSectionCard
      section="today"
      className="flex-row flex-nowrap items-center gap-2.5 overflow-x-auto rd-scroll-thin"
    >
      <Link
        to="/agents/approvals"
        className={cn(
          "flex h-9 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-[13px] font-semibold",
          approvals.length > 0
            ? "bg-rd-today-accent text-white"
            : "bg-white/10 text-white/80",
        )}
      >
        {approvals.length} decision{approvals.length === 1 ? "" : "s"} waiting ·
        Review
      </Link>
      {vipMail.length > 0 && (
        <Link
          to="/inbox"
          search={{ filter: "vip" }}
          className="flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-white/10 px-3.5 text-[13px] font-semibold text-white/90"
        >
          <Star aria-hidden="true" className="size-3.5 fill-current" />{" "}
          {vipMail.length} VIP email{vipMail.length === 1 ? "" : "s"} waiting
        </Link>
      )}
      {nothingWaiting ? (
        <span className="truncate text-sm text-white/70">
          Nothing needs you right now.
        </span>
      ) : (
        groups.map((group) => <AgentChip key={group.agentId} group={group} />)
      )}
    </DarkSectionCard>
  )
}

function NeedsYouCardFallback() {
  return <Skeleton className="h-[52px] rounded-3xl" />
}

/**
 * Today's one-line strip of everything waiting on the owner: decisions
 * waiting plus each agent's recent notifications, one chip per agent that
 * expands into a floating panel on click
 * (docs/design/ui-review-decisions.md fix pass, "Today"). Replaces the
 * separate Decisions/Overnight cards.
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
