import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import type { ApprovalPublic } from "@/client"
import { AgentsService } from "@/client"
import { Chip } from "@/components/ui/chip"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import {
  APPROVALS_QUERY_KEY,
  usePendingApprovals,
} from "@/hooks/usePendingApprovals"
import { formatRelativeTime } from "@/lib/format"
import { sectionAccentClasses } from "@/lib/sections"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

const DECISIONS_LIMIT = 3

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
    <div className="flex flex-col gap-2.5 rounded-[18px] bg-rd-surface-subtle p-4">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-rd-ink-2">
          {approval.agent_name}
        </span>
        <span className="text-rd-muted">
          Expires {formatRelativeTime(approval.expires_at)}
        </span>
      </div>
      <p className="text-sm leading-[1.45] text-rd-ink">
        {approval.payload_summary ?? approval.action_type}
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={decide.isPending}
          onClick={() => decide.mutate("approved")}
          className={cn(
            "h-9 rounded-full px-4 text-[13px] font-semibold text-white disabled:opacity-60",
            sectionAccentClasses("agents"),
          )}
        >
          Approve
        </button>
        <Link
          to="/agents/approvals"
          search={{ approval: approval.id }}
          className="flex h-9 items-center rounded-full bg-rd-ink px-4 text-[13px] font-semibold text-white"
        >
          Edit
        </Link>
        <button
          type="button"
          disabled={decide.isPending}
          onClick={() => decide.mutate("rejected")}
          className="h-9 rounded-full px-3 text-[13px] text-rd-muted disabled:opacity-60"
        >
          Reject
        </button>
      </div>
    </div>
  )
}

export function DecisionsCard() {
  const { count, approvals } = usePendingApprovals()
  const visible = approvals.slice(0, DECISIONS_LIMIT)

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Decisions waiting"
        trailing={
          count > 0 ? <Chip section="today">{count} pending</Chip> : undefined
        }
      />
      {visible.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">
          Nothing is waiting on your decision.
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          {visible.map((approval) => (
            <DecisionRow key={approval.id} approval={approval} />
          ))}
        </div>
      )}
    </SurfaceCard>
  )
}
