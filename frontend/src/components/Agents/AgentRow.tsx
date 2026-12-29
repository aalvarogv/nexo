import { Link } from "@tanstack/react-router"

import type {
  AgentOverviewPublic,
  AgentRunPublic,
  LocalWorkerStatusPublic,
} from "@/client"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { StatusCell, StatusDot } from "@/components/ui/status-cell"
import {
  agentHealthLabel,
  agentHealthState,
  agentOutcome,
  runHistoryStates,
} from "@/lib/agentHealth"
import { cn } from "@/lib/utils"

const HISTORY_LENGTH = 7

interface AgentRowProps {
  agent: AgentOverviewPublic
  departmentName: string
  runs: AgentRunPublic[]
  workerStatus?: LocalWorkerStatusPublic | null
}

export function AgentRow({
  agent,
  departmentName,
  runs,
  workerStatus,
}: AgentRowProps) {
  const state = agentHealthState(agent)
  const outcome = agentOutcome(agent, runs[0], workerStatus)
  const history = runHistoryStates(runs, HISTORY_LENGTH)

  return (
    <Link
      to="/agents/$agentId"
      params={{ agentId: agent.id }}
      data-testid="agent-row"
      aria-label={`${agent.name}, ${departmentName}: ${agentHealthLabel(agent)}`}
      className="flex flex-col gap-2 border-t border-rd-divider py-3 first:border-t-0 sm:flex-row sm:items-center sm:gap-3.5"
    >
      <div className="flex items-center gap-3">
        <AgentAvatar name={agent.name} section="agents" />
        <div className="min-w-0 flex-1 sm:w-[120px] sm:flex-none">
          <div className="truncate text-[15px] font-bold text-rd-ink">
            {agent.name}
          </div>
          <div className="truncate text-xs text-rd-muted">{departmentName}</div>
        </div>
        <div className="flex items-center gap-2 sm:w-[110px] sm:flex-none">
          <StatusDot state={state} />
          <span
            className={cn(
              "text-[13px] font-medium",
              state === "failed" ? "text-destructive" : "text-rd-ink",
            )}
          >
            {agentHealthLabel(agent)}
          </span>
        </div>
      </div>
      <div className="flex gap-1 pl-[52px] sm:pl-0" aria-hidden="true">
        {/* A fixed-length strip recomputed whole on every fetch, never
            reordered or patched in place, so an index key is safe here. */}
        {history.map((runState, i) => (
          <StatusCell key={i} state={runState} />
        ))}
      </div>
      <p className="min-w-0 pl-[52px] text-[13px] leading-[1.45] text-rd-ink-2 sm:flex-1 sm:pl-0">
        {outcome ?? "No runs yet."}
      </p>
    </Link>
  )
}
