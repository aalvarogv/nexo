import { Link } from "@tanstack/react-router"

import type { AgentOverviewPublic } from "@/client"
import { HeroCard } from "@/components/ui/hero-card"
import { isAgentHealthy } from "@/lib/agentHealth"

interface ControlRoomHeroProps {
  agents: AgentOverviewPublic[]
}

export function ControlRoomHero({ agents }: ControlRoomHeroProps) {
  const healthy = agents.filter(isAgentHealthy)
  const failed = agents.filter((a) => !isAgentHealthy(a))

  return (
    <HeroCard section="agents" kicker="Now">
      <div className="flex items-baseline gap-2.5">
        <span className="text-6xl font-bold tracking-tight">
          {healthy.length} of {agents.length}
        </span>
        <span className="text-base text-white/85">agents healthy</span>
      </div>
      {failed.length > 0 && (
        <div className="mt-auto flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-white/90">
            {failed[0].name} failed.
            {failed.length > 1 &&
              ` ${failed.length - 1} more need${failed.length === 2 ? "s" : ""} attention.`}
          </p>
          <Link
            to="/agents/$agentId"
            params={{ agentId: failed[0].id }}
            className="inline-flex h-11 items-center rounded-full bg-white px-5 text-sm font-semibold text-rd-agents-strong"
          >
            Fix {failed[0].name}
          </Link>
        </div>
      )}
    </HeroCard>
  )
}
