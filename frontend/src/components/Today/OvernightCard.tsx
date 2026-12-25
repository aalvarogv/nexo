import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { Suspense } from "react"

import { AgentsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { ListRow } from "@/components/ui/list-row"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import {
  NOTIFICATIONS_QUERY_KEY,
  notificationsQueryOptions,
} from "@/hooks/useNotifications"

function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

const OVERNIGHT_LIMIT = 4

function OvernightCardContent() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data } = useSuspenseQuery(notificationsQueryOptions())
  const { data: overview } = useSuspenseQuery(agentsOverviewQueryOptions())

  const markRead = useMutation({
    mutationFn: (notificationId: string) =>
      AgentsService.markNotificationRead({
        path: { notification_id: notificationId },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_QUERY_KEY })
    },
  })

  const notifications = data.data.slice(0, OVERNIGHT_LIMIT)
  const agentName = (agentId: string) =>
    overview.data.find((agent) => agent.id === agentId)?.name ?? "Agent"

  function open(notificationId: string, approvalId: string | null) {
    markRead.mutate(notificationId)
    if (approvalId) {
      navigate({ to: "/agents/approvals", search: { approval: approvalId } })
    } else {
      navigate({ to: "/agents" })
    }
  }

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Overnight"
        trailing={
          <Link to="/agents" className="text-[13px] text-rd-muted">
            Control room
          </Link>
        }
      />
      {notifications.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">Nothing new overnight.</p>
      ) : (
        notifications.map((notification) => (
          <ListRow
            key={notification.id}
            leading={
              <AgentAvatar
                name={agentName(notification.agent_id)}
                section="agents"
                size="sm"
              />
            }
            title={agentName(notification.agent_id)}
            subtitle={notification.body}
            trailing={
              <button
                type="button"
                onClick={() => open(notification.id, notification.approval_id)}
                className="h-[34px] shrink-0 rounded-full bg-rd-ink px-3.5 text-xs font-semibold text-white"
              >
                Open
              </button>
            }
          />
        ))
      )}
    </SurfaceCard>
  )
}

function OvernightCardFallback() {
  return <Skeleton className="h-64 rounded-3xl" />
}

export function OvernightCard() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<OvernightCardFallback />}>
        <OvernightCardContent />
      </Suspense>
    </QueryErrorCard>
  )
}
