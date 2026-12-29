import type { AgentOverviewPublic } from "@/client"
import { AgentControls } from "@/components/Agents/AgentControls"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"

interface ControlsCardProps {
  agents: AgentOverviewPublic[]
}

/** Run now / Pause / mode, per agent, each confirming first (§6 "Controls card"). */
function ControlsCard({ agents }: ControlsCardProps) {
  return (
    <SurfaceCard>
      <SurfaceCardHeader title="Controls" />
      <ul className="flex flex-col gap-0">
        {agents.map((agent) => (
          <li
            key={agent.id}
            className="flex flex-col gap-2 border-t border-rd-divider py-3 first:border-t-0 sm:flex-row sm:items-center sm:justify-between"
          >
            <span className="text-[15px] font-medium text-rd-ink">
              {agent.name}
            </span>
            <AgentControls agent={agent} />
          </li>
        ))}
      </ul>
    </SurfaceCard>
  )
}

export { ControlsCard }
