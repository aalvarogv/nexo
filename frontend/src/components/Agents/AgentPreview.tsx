import { Link } from "@tanstack/react-router"

import type {
  AgentOverviewPublic,
  AgentRunPublic,
  LocalWorkerStatusPublic,
} from "@/client"
import { AgentAvatar } from "@/components/ui/agent-avatar"
import { SurfaceCard } from "@/components/ui/surface-card"
import {
  agentHealthLabel,
  agentHealthState,
  agentOutcome,
} from "@/lib/agentHealth"

interface AgentPreviewProps {
  agent: AgentOverviewPublic
  departmentName: string
  mostRecentRun: AgentRunPublic | undefined
  workerStatus?: LocalWorkerStatusPublic | null
}

/**
 * A lightweight, agent-agnostic preview, deliberately not a copy of each
 * agent's own specialised panel (FlorentinoPanel etc. — far too much to
 * embed here) — just enough real, already-fetched detail to decide
 * whether to open the full page.
 */
export function AgentPreview({
  agent,
  departmentName,
  mostRecentRun,
  workerStatus,
}: AgentPreviewProps) {
  const outcome = agentOutcome(agent, mostRecentRun, workerStatus)
  // The health label already says "Dry run" for an idle agent in dry-run
  // mode, so a second "Dry run" mode pill right after it would just repeat
  // itself — only show the mode when it isn't already implied.
  const showMode = agentHealthState(agent) !== "dry-run"

  return (
    <SurfaceCard className="hidden gap-4 lg:flex">
      <div className="flex items-center gap-3">
        <AgentAvatar name={agent.name} section="agents" size="lg" />
        <div className="min-w-0">
          <div className="truncate text-xl font-bold text-rd-ink">
            {agent.name}
          </div>
          <div className="truncate text-xs font-semibold text-rd-muted">
            {departmentName}
          </div>
        </div>
      </div>
      {agent.description && (
        <p className="text-sm leading-[1.5] text-rd-ink-2">
          {agent.description}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 text-xs text-rd-muted">
        <span>{agentHealthLabel(agent)}</span>
        {showMode && (
          <>
            <span aria-hidden="true">·</span>
            <span>{agent.mode === "live" ? "Live" : "Dry run"}</span>
          </>
        )}
      </div>
      {outcome && <p className="text-sm text-rd-ink-2">{outcome}</p>}
      <Link
        to="/agents/$agentId"
        params={{ agentId: agent.id }}
        className="mt-auto inline-flex h-11 items-center justify-center rounded-full bg-rd-divider px-5 text-sm font-semibold text-rd-ink"
      >
        Open {agent.name}
      </Link>
    </SurfaceCard>
  )
}
