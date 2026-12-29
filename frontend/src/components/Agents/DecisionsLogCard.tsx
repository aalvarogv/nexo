import { useSuspenseQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useMemo, useState } from "react"

import type { AgentOverviewPublic } from "@/client"
import { AgentsService } from "@/client"
import { Badge } from "@/components/ui/badge"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatRelativeTime } from "@/lib/format"

const RETENTION_DAYS = 90

type DecisionFilter = "all" | "approved" | "edited" | "rejected"

function decisionsSinceQueryOptions() {
  const since = new Date()
  since.setDate(since.getDate() - RETENTION_DAYS)
  return {
    queryKey: ["agents", "approvals", "decisions-log", since.toISOString()],
    queryFn: async () =>
      (
        await AgentsService.readApprovals({
          query: { resolved_since: since.toISOString() },
        })
      ).data.data,
  }
}

function decisionLabel(status: string, edited: boolean): string {
  if (status === "approved") return edited ? "Approved (edited)" : "Approved"
  if (status === "rejected") return "Rejected"
  if (status === "expired") return "Expired"
  if (status === "failed") return "Failed"
  return status
}

function decisionBadgeVariant(
  status: string,
): "default" | "secondary" | "destructive" {
  if (status === "rejected" || status === "failed") return "destructive"
  if (status === "approved") return "default"
  return "secondary"
}

interface DecisionsLogCardProps {
  agents: AgentOverviewPublic[]
}

/**
 * What the owner actually decided on proposed actions, last 90 days — a
 * read view over the existing `Approval` data (no new table), filtered
 * client-side. The full, further-filterable history lives on
 * `/agents/approvals`'s History tab; this is the at-a-glance summary.
 */
function DecisionsLogCard({ agents }: DecisionsLogCardProps) {
  const { data: decisions } = useSuspenseQuery(decisionsSinceQueryOptions())
  const [agentId, setAgentId] = useState<string>("all")
  const [decisionFilter, setDecisionFilter] = useState<DecisionFilter>("all")

  const filtered = useMemo(
    () =>
      decisions.filter((d) => {
        if (agentId !== "all" && d.agent_id !== agentId) return false
        if (decisionFilter === "all") return true
        if (decisionFilter === "edited")
          return d.status === "approved" && d.edited_payload !== null
        return d.status === decisionFilter
      }),
    [decisions, agentId, decisionFilter],
  )

  const agentsWithDecisions = agents.filter((a) =>
    decisions.some((d) => d.agent_id === a.id),
  )

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Your decisions log"
        trailing={
          <Link
            to="/agents/approvals"
            className="text-sm font-medium text-muted-foreground hover:text-foreground"
          >
            Full history
          </Link>
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <Select value={agentId} onValueChange={setAgentId}>
          <SelectTrigger aria-label="Filter by agent" className="w-[160px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All agents</SelectItem>
            {agentsWithDecisions.map((a) => (
              <SelectItem key={a.id} value={a.id}>
                {a.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={decisionFilter}
          onValueChange={(value) => setDecisionFilter(value as DecisionFilter)}
        >
          <SelectTrigger aria-label="Filter by decision" className="w-[160px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Every decision</SelectItem>
            <SelectItem value="approved">Approved</SelectItem>
            <SelectItem value="edited">Approved (edited)</SelectItem>
            <SelectItem value="rejected">Rejected</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {filtered.length === 0 ? (
        <p className="py-4 text-sm text-muted-foreground">
          No decisions in the last {RETENTION_DAYS} days
          {agentId !== "all" || decisionFilter !== "all"
            ? " matching those filters"
            : ""}
          .
        </p>
      ) : (
        <ul className="mt-2 flex flex-col gap-2">
          {filtered.slice(0, 10).map((decision) => (
            <li
              key={decision.id}
              className="flex items-center justify-between gap-3 border-t border-rd-divider py-2 text-sm first:border-t-0"
            >
              <div className="min-w-0">
                <p className="truncate font-medium text-rd-ink">
                  {decision.agent_name} ·{" "}
                  {decision.action_type.replace(/_/g, " ")}
                </p>
                <p className="text-xs text-rd-muted">
                  {decision.resolved_at
                    ? formatRelativeTime(decision.resolved_at)
                    : "—"}
                </p>
              </div>
              <Badge variant={decisionBadgeVariant(decision.status)}>
                {decisionLabel(
                  decision.status,
                  decision.edited_payload !== null,
                )}
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </SurfaceCard>
  )
}

export { DecisionsLogCard }
