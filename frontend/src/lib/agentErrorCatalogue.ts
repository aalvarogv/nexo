import type { AgentOverviewPublic, AgentRunPublic } from "@/client"
import { formatDuration, formatRelativeTime, formatTime } from "@/lib/format"

// Agents whose own work can stall on the local Ollama worker (ADR 0015,
// app.agents.core.llm.check_local_worker_health) — the only ones for
// which "Waiting for your local worker" is a real, current state rather
// than a guess.
export const WORKER_DEPENDENT_SLUGS = new Set(["pat", "florentino", "mourinho"])

// Mirrors app.agents.core.errors.classify_run_error's buckets. A run
// whose error_type isn't one of these (or is null) falls back to its own
// already-sanitised `error` text instead of guessing a cause.
const ERROR_SUMMARIES: Record<string, string> = {
  rate_limited: "Hit a rate limit calling an external service.",
  auth: "An external service rejected its credentials.",
  timeout: "A step took too long to respond.",
  network: "Couldn't reach an external service.",
  upstream_error: "An external service had a server error.",
  missing_config: "Is missing configuration it needs to run.",
  stalled: "Didn't finish in time — likely a backend restart mid-run.",
}

/** The plain-English line for a failed run's cause — never the raw error. */
export function failureSummary(
  run: Pick<AgentRunPublic, "error_type" | "error">,
): string {
  if (run.error_type && run.error_type in ERROR_SUMMARIES) {
    return ERROR_SUMMARIES[run.error_type]
  }
  return run.error ?? "Failed for an unknown reason."
}

/** What happens next for a failed run: retry time, next slot, an
 * approval waiting on the owner, or "run it again" for a manual-only
 * agent. Checked in that order since a retryable failure already has its
 * own retry, regardless of anything else waiting. */
export function nextStepMessage(params: {
  run: Pick<AgentRunPublic, "retryable" | "retry_after_seconds">
  hasPendingApproval: boolean
  hasSchedule: boolean
  nextRunAt?: string | null
}): string {
  const { run, hasPendingApproval, hasSchedule, nextRunAt } = params
  if (run.retryable) {
    return run.retry_after_seconds != null
      ? `Retrying automatically in about ${formatDuration(run.retry_after_seconds)}.`
      : "Retrying automatically at its next scheduled run."
  }
  if (hasPendingApproval) {
    return "Waiting for you to approve a pending action."
  }
  if (hasSchedule) {
    return nextRunAt
      ? `Will run again ${formatRelativeTime(nextRunAt)}.`
      : "Will run again at its next scheduled time."
  }
  return "Run it again when you're ready."
}

/** "Waiting for your local worker since 14:32" — same wording as the
 * prep-pack status (ApplicationDetail.tsx), reused here for an agent
 * whose own pending work depends on it. */
export function workerWaitingMessage(pendingSince: string): string {
  return `Waiting for your local worker since ${formatTime(pendingSince)}`
}

export function dependsOnLocalWorker(agentSlug: string): boolean {
  return WORKER_DEPENDENT_SLUGS.has(agentSlug)
}

export function hasSchedule(
  agent: Pick<AgentOverviewPublic, "schedule">,
): boolean {
  return agent.schedule != null
}
