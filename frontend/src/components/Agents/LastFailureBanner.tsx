import { TriangleAlert } from "lucide-react"

import type { AgentOverviewPublic, AgentRunPublic } from "@/client"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { useDeveloperMode } from "@/hooks/useDeveloperMode"
import { useLocalWorkerStatus } from "@/hooks/useLocalWorkerStatus"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"
import {
  dependsOnLocalWorker,
  failureSummary,
  hasSchedule,
  nextStepMessage,
  workerWaitingMessage,
} from "@/lib/agentErrorCatalogue"
import { formatRelativeTime } from "@/lib/format"

interface LastFailureBannerProps {
  agent: Pick<AgentOverviewPublic, "id" | "slug" | "schedule" | "next_run_at">
  mostRecentRun: AgentRunPublic | undefined
}

/**
 * What happened, when, and what happens next — in plain English, at the
 * top of an agent's page. Shown when its latest run failed, or when it's
 * degraded for a reason that isn't a run failure at all (its own pending
 * work is stuck waiting on the local worker). Never both: an actual
 * failure takes priority.
 */
export function LastFailureBanner({
  agent,
  mostRecentRun,
}: LastFailureBannerProps) {
  const { enabled: developerMode } = useDeveloperMode()
  const { count: pendingApprovals } = usePendingApprovals(agent.id)
  const failed = mostRecentRun?.status === "failed"
  const needsWorker = dependsOnLocalWorker(agent.slug)
  const { data: workerStatus } = useLocalWorkerStatus(needsWorker && !failed)

  if (failed && mostRecentRun) {
    return (
      <Alert variant="destructive" data-testid="last-failure-banner">
        <TriangleAlert />
        <AlertTitle>Last failure</AlertTitle>
        <AlertDescription>
          <p>
            {failureSummary(mostRecentRun)}
            {mostRecentRun.finished_at &&
              ` — ${formatRelativeTime(mostRecentRun.finished_at)}`}
          </p>
          <p>
            {nextStepMessage({
              run: mostRecentRun,
              hasPendingApproval: pendingApprovals > 0,
              hasSchedule: hasSchedule(agent),
              nextRunAt: agent.next_run_at,
            })}
          </p>
          {developerMode && (
            <p className="text-xs text-muted-foreground">
              error_type: {mostRecentRun.error_type ?? "none"} —{" "}
              {mostRecentRun.error}
            </p>
          )}
        </AlertDescription>
      </Alert>
    )
  }

  if (needsWorker && workerStatus?.offline && workerStatus.pending_since) {
    return (
      <Alert data-testid="last-failure-banner">
        <TriangleAlert />
        <AlertTitle>Needs attention</AlertTitle>
        <AlertDescription>
          <p>{workerWaitingMessage(workerStatus.pending_since)}</p>
        </AlertDescription>
      </Alert>
    )
  }

  return null
}
