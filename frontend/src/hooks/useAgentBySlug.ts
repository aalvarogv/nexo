import { useQuery } from "@tanstack/react-query"

import type { AgentOverviewPublic } from "@/client"
import { AgentsService } from "@/client"

// Same query key the Agents control room uses, so a visit to either page
// shares one cached fetch.
function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

export function useAgentBySlug(slug: string): AgentOverviewPublic | undefined {
  const { data } = useQuery(agentsOverviewQueryOptions())
  return data?.data.find((agent) => agent.slug === slug)
}
