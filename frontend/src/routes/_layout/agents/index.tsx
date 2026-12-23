import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Suspense } from "react"

import { AgentsService } from "@/client"
import { AgentCard, AgentCardSkeleton } from "@/components/Agents/AgentCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"

function agentsOverviewQueryOptions() {
  return {
    queryKey: ["agents", "overview"],
    queryFn: async () => (await AgentsService.readAgentsOverview()).data,
  }
}

function departmentsQueryOptions() {
  return {
    queryKey: ["agents", "departments"],
    queryFn: async () => (await AgentsService.readDepartments()).data,
  }
}

function AgentsOverviewContent() {
  const { data: overview } = useSuspenseQuery(agentsOverviewQueryOptions())
  const { data: departments } = useSuspenseQuery(departmentsQueryOptions())

  const agentsByDepartment = departments.data
    .map((department) => ({
      department,
      agents: overview.data.filter((a) => a.department_id === department.id),
    }))
    .filter(({ agents }) => agents.length > 0)

  if (agentsByDepartment.length === 0) {
    return <p className="text-muted-foreground">No agents yet.</p>
  }

  return (
    <div className="flex flex-col gap-8">
      {agentsByDepartment.map(({ department, agents }) => (
        <div key={department.id} className="flex flex-col gap-3">
          <h2 className="text-lg font-semibold tracking-tight">
            {department.name}
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {agents.map((agent) => (
              <AgentCard
                key={agent.id}
                agent={agent}
                departmentColour={department.colour}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function AgentsOverviewFallback() {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {["a", "b", "c"].map((key) => (
        <AgentCardSkeleton key={key} />
      ))}
    </div>
  )
}

function AgentsOverview() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Agents</h1>
          <p className="text-muted-foreground">
            Your personal agents, grouped by department
          </p>
        </div>
        <div className="flex items-center gap-4">
          <Link
            to="/agents/approvals"
            className="text-sm font-medium text-muted-foreground hover:text-foreground"
          >
            View approvals
          </Link>
          <Link
            to="/agents/stats"
            className="text-sm font-medium text-muted-foreground hover:text-foreground"
          >
            View stats
          </Link>
        </div>
      </div>
      <QueryErrorCard>
        <Suspense fallback={<AgentsOverviewFallback />}>
          <AgentsOverviewContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/agents/")({
  component: AgentsOverview,
  head: () => ({
    meta: [
      {
        title: "Agents - Nexo",
      },
    ],
  }),
})
