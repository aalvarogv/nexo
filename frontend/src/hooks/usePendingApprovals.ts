import { useQuery } from "@tanstack/react-query"

import type { ApprovalPublic } from "@/client"
import { AgentsService } from "@/client"

// Prefix shared with the inbox's own queries, so invalidating
// ["agents", "approvals"] after a decision also refreshes every badge.
export const APPROVALS_QUERY_KEY = ["agents", "approvals"] as const

export function pendingApprovalsQueryOptions() {
  return {
    queryKey: [...APPROVALS_QUERY_KEY, { status: "pending" }],
    queryFn: async (): Promise<ApprovalPublic[]> =>
      (await AgentsService.readApprovals({ query: { status: "pending" } })).data
        .data,
    refetchInterval: 60_000,
  }
}

// One shared query for every nav badge (sidebar, mobile tab bar, agent
// detail) — TanStack Query dedupes it, so several badges cost one request.
export function usePendingApprovals(agentId?: string): {
  count: number
  approvals: ApprovalPublic[]
} {
  const { data } = useQuery(pendingApprovalsQueryOptions())
  const approvals = (data ?? []).filter(
    (approval) => agentId === undefined || approval.agent_id === agentId,
  )
  return { count: approvals.length, approvals }
}
