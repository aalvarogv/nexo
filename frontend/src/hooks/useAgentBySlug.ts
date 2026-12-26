import { useQuery } from "@tanstack/react-query"

import type { AgentOverviewPublic } from "@/client"
import { AgentsService } from "@/client"

// Same query key the Agents control room uses, so a visit to either page
// shares one cached fetch.
export function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

export function useAgentBySlug(slug: string): AgentOverviewPublic | undefined {
  const { data } = useQuery(agentsOverviewQueryOptions())
  return data?.data.find((agent) => agent.slug === slug)
}

// Which agent slugs actually exist (have an `Agent` row) — an empty set
// while the overview is still loading, so nothing is shown as "held" or
// "delivered" before it's known either way.
export function useBuiltAgentSlugs(): ReadonlySet<string> {
  const { data } = useQuery(agentsOverviewQueryOptions())
  return new Set(data?.data.map((agent) => agent.slug) ?? [])
}
