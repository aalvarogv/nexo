import type {
  AgentOverviewPublic,
  AgentRunPublic,
  LocalWorkerStatusPublic,
} from "@/client"
import type { RunState } from "@/components/ui/status-cell"
import {
  dependsOnLocalWorker,
  failureSummary,
  workerWaitingMessage,
} from "@/lib/agentErrorCatalogue"

type AgentStatusFields = Pick<AgentOverviewPublic, "status" | "mode">

/**
 * An agent's own current health, reusing the run-outcome colour language
 * (status-cell.tsx) since the two map onto the same five states. Distinct
 * from a single run's own status below: "paused"/"dry run" describe the
 * agent, not any one run.
 */
export function agentHealthState(agent: AgentStatusFields): RunState {
  if (agent.status === "error") return "failed"
  if (agent.status === "running") return "running"
  if (agent.status === "paused") return "not-run"
  return agent.mode === "dry_run" ? "dry-run" : "succeeded"
}

const HEALTH_LABELS: Record<RunState, string> = {
  failed: "Failed",
  running: "Running",
  "not-run": "Paused",
  "dry-run": "Dry run",
  succeeded: "Healthy",
}

export function agentHealthLabel(agent: AgentStatusFields): string {
  return HEALTH_LABELS[agentHealthState(agent)]
}

/** Whether an agent counts toward the control room's "N of M healthy" tally. */
export function isAgentHealthy(agent: AgentStatusFields): boolean {
  return agent.status !== "error"
}

function runToState(status: string): RunState {
  return status === "succeeded" || status === "failed" || status === "running"
    ? status
    : "not-run"
}

/**
 * The last `count` runs' outcomes, oldest first, padded with "not-run" on
 * the left when there's less history than `count`. A run's own status
 * never distinguishes dry-run from live (AgentRun has no such field — only
 * the agent's *current* mode is known, not what each past run used), so
 * "dry-run" never appears here even for an agent that runs in dry-run mode.
 */
export function runHistoryStates(
  runs: AgentRunPublic[],
  count: number,
): RunState[] {
  const states = runs
    .slice(0, count)
    .reverse()
    .map((r) => runToState(r.status))
  const padding = Array<RunState>(Math.max(0, count - states.length)).fill(
    "not-run",
  )
  return [...padding, ...states]
}

/**
 * A real one-line outcome for an agent row: a failed run's plain-English
 * cause (the same catalogue text as its "Last failure" block), the local
 * worker waiting on it, its summary, or what it's doing right now if
 * mid-run. Never fabricated narrative — only what the agent itself
 * reported.
 */
export function agentOutcome(
  agent: Pick<AgentOverviewPublic, "current_step" | "slug">,
  mostRecentRun: AgentRunPublic | undefined,
  workerStatus?: LocalWorkerStatusPublic | null,
): string | null {
  if (agent.current_step) return `Currently: ${agent.current_step}`
  if (mostRecentRun?.status === "failed") return failureSummary(mostRecentRun)
  if (
    dependsOnLocalWorker(agent.slug) &&
    workerStatus?.offline &&
    workerStatus.pending_since
  ) {
    return workerWaitingMessage(workerStatus.pending_since)
  }
  if (!mostRecentRun) return null
  return mostRecentRun.summary
}

const EVENT_TYPE_LABELS: Record<string, string> = {
  job_mail: "job emails",
  target_roles: "target roles",
}

/** "3 job emails" from a raw event_type, humanised without inventing one. */
export function handoffWhat(eventType: string, count: number): string {
  const label = EVENT_TYPE_LABELS[eventType] ?? eventType.replace(/_/g, " ")
  return `${count} ${label}`
}
