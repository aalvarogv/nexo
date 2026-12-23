import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { X } from "lucide-react"
import { Suspense, useEffect, useRef } from "react"
import { z } from "zod"

import type { ApprovalPublic } from "@/client"
import { AgentsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Badge } from "@/components/ui/badge"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import { APPROVALS_QUERY_KEY } from "@/hooks/usePendingApprovals"
import { formatRelativeTime } from "@/lib/relativeTime"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

// `agent` filters the inbox to one agent (linked from its detail page);
// `approval` highlights one row (linked from its notification).
const searchSchema = z.object({
  agent: z.string().uuid().optional().catch(undefined),
  approval: z.string().uuid().optional().catch(undefined),
})

function approvalsQueryOptions(agentId: string | undefined) {
  return {
    queryKey: [...APPROVALS_QUERY_KEY, "inbox", { agentId }],
    queryFn: async () =>
      (
        await AgentsService.readApprovals({
          query: agentId ? { agent_id: agentId } : undefined,
        })
      ).data,
  }
}

function statusBadgeVariant(
  status: string,
): "secondary" | "destructive" | "outline" {
  if (status === "rejected" || status === "expired") return "destructive"
  if (status === "approved") return "secondary"
  return "outline"
}

function ApprovalRow({
  approval,
  highlighted,
}: {
  approval: ApprovalPublic
  highlighted: boolean
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") =>
      AgentsService.decideApprovalNow({
        path: { approval_id: approval.id },
        body: { decision },
      }),
    onSuccess: () => {
      showSuccessToast("Approval updated")
      queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
    },
    onError: (err: Error) => handleError.call(showErrorToast, err),
  })

  const isPending = approval.status === "pending"
  const rowRef = useRef<HTMLLIElement>(null)

  useEffect(() => {
    if (highlighted) {
      rowRef.current?.scrollIntoView({ block: "center" })
    }
  }, [highlighted])

  return (
    <li
      ref={rowRef}
      data-testid={`approval-${approval.id}`}
      aria-current={highlighted ? "true" : undefined}
      className={cn(
        "flex flex-col gap-2 rounded-lg border p-3",
        highlighted && "ring-2 ring-primary",
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-col">
          <span className="text-sm font-medium">{approval.agent_name}</span>
          <span className="text-xs text-muted-foreground">
            {approval.action_type}
          </span>
        </div>
        <Badge variant={statusBadgeVariant(approval.status)}>
          {approval.status}
        </Badge>
      </div>
      {approval.payload_summary && (
        <p className="text-sm">{approval.payload_summary}</p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>Requested {formatRelativeTime(approval.requested_at)}</span>
        <span>
          {isPending
            ? `Expires ${formatRelativeTime(approval.expires_at)}`
            : approval.resolved_at &&
              `Resolved ${formatRelativeTime(approval.resolved_at)}`}
        </span>
      </div>
      {isPending && (
        <div className="flex items-center gap-2">
          <LoadingButton
            size="sm"
            loading={decide.isPending && decide.variables === "approved"}
            disabled={decide.isPending}
            onClick={() => decide.mutate("approved")}
          >
            Approve
          </LoadingButton>
          <LoadingButton
            size="sm"
            variant="outline"
            loading={decide.isPending && decide.variables === "rejected"}
            disabled={decide.isPending}
            onClick={() => decide.mutate("rejected")}
          >
            Reject
          </LoadingButton>
        </div>
      )}
    </li>
  )
}

function ApprovalsList({
  approvals,
  highlightedId,
}: {
  approvals: ApprovalPublic[]
  highlightedId: string | undefined
}) {
  if (approvals.length === 0) {
    return <p className="text-sm text-muted-foreground">Nothing here.</p>
  }
  return (
    <ul className="flex flex-col gap-2">
      {approvals.map((approval) => (
        <ApprovalRow
          key={approval.id}
          approval={approval}
          highlighted={approval.id === highlightedId}
        />
      ))}
    </ul>
  )
}

function ApprovalsInboxContent() {
  const { agent: agentId, approval: highlightedId } = Route.useSearch()
  const { data } = useSuspenseQuery(approvalsQueryOptions(agentId))

  const pending = data.data.filter((a) => a.status === "pending")
  const history = data.data.filter((a) => a.status !== "pending")
  // A notification may point at an approval already resolved since — open
  // the tab it actually lives in.
  const highlightedInHistory = history.some((a) => a.id === highlightedId)
  const agentName = data.data[0]?.agent_name ?? "this agent"

  return (
    <div className="flex flex-col gap-3">
      {agentId && (
        <div className="flex items-center gap-2 text-sm">
          <Badge variant="secondary" className="gap-1">
            Agent: {agentName}
            <Link
              to="/agents/approvals"
              aria-label="Clear agent filter"
              className="rounded-sm hover:text-foreground"
            >
              <X className="size-3" />
            </Link>
          </Badge>
        </div>
      )}
      <ApprovalsTabs
        pending={pending}
        history={history}
        highlightedId={highlightedId}
        defaultTab={highlightedInHistory ? "history" : "pending"}
      />
    </div>
  )
}

function ApprovalsTabs({
  pending,
  history,
  highlightedId,
  defaultTab,
}: {
  pending: ApprovalPublic[]
  history: ApprovalPublic[]
  highlightedId: string | undefined
  defaultTab: "pending" | "history"
}) {
  return (
    <Tabs defaultValue={defaultTab}>
      <TabsList>
        <TabsTrigger value="pending">Pending ({pending.length})</TabsTrigger>
        <TabsTrigger value="history">History ({history.length})</TabsTrigger>
      </TabsList>
      <TabsContent value="pending">
        <ApprovalsList approvals={pending} highlightedId={highlightedId} />
      </TabsContent>
      <TabsContent value="history">
        <ApprovalsList approvals={history} highlightedId={highlightedId} />
      </TabsContent>
    </Tabs>
  )
}

function ApprovalsInboxFallback() {
  return (
    <div className="flex flex-col gap-2">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  )
}

function ApprovalsInbox() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Approvals</h1>
          <p className="text-muted-foreground">
            Level-3 actions waiting on your decision
          </p>
        </div>
        <Link
          to="/agents"
          className="text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          Back to agents
        </Link>
      </div>
      <QueryErrorCard>
        <Suspense fallback={<ApprovalsInboxFallback />}>
          <ApprovalsInboxContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/agents/approvals")({
  component: ApprovalsInbox,
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      {
        title: "Approvals - Nexo",
      },
    ],
  }),
})
