import { useSuspenseQueries, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { Suspense } from "react"
import { z } from "zod"

import { AgentsService } from "@/client"
import { AgentPreview } from "@/components/Agents/AgentPreview"
import { AgentRow } from "@/components/Agents/AgentRow"
import { ControlRoomHero } from "@/components/Agents/ControlRoomHero"
import { ControlsCard } from "@/components/Agents/ControlsCard"
import { CostUsageCard } from "@/components/Agents/CostUsageCard"
import { DecisionsLogCard } from "@/components/Agents/DecisionsLogCard"
import { TodaysTimeline } from "@/components/Agents/TodaysTimeline"
import { YourPcCard } from "@/components/Agents/YourPcCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { SegmentedControl } from "@/components/ui/segmented-control"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { useLocalWorkerStatus } from "@/hooks/useLocalWorkerStatus"
import { dependsOnLocalWorker } from "@/lib/agentErrorCatalogue"
import { isAgentHealthy } from "@/lib/agentHealth"

const RUN_HISTORY_LIMIT = 7

type OverviewView = "dashboard" | "room"

const searchSchema = z.object({
  view: z.enum(["dashboard", "room"]).optional().catch(undefined),
})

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

function agentRunsQueryOptions(agentId: string) {
  return {
    queryKey: ["agents", agentId, "runs", RUN_HISTORY_LIMIT],
    queryFn: async () =>
      (
        await AgentsService.readAgentRuns({
          path: { agent_id: agentId },
          query: { limit: RUN_HISTORY_LIMIT },
        })
      ).data.data,
  }
}

function ControlRoomContent() {
  const { data: overview } = useSuspenseQuery(agentsOverviewQueryOptions())
  const { data: departments } = useSuspenseQuery(departmentsQueryOptions())
  const runsByAgent = useSuspenseQueries({
    queries: overview.data.map((agent) => agentRunsQueryOptions(agent.id)),
    combine: (results) => results.map((r) => r.data),
  })
  // One shared poll for every row whose agent depends on the local
  // worker (Pat, Florentino, Mourinho) — see lib/agentErrorCatalogue.ts.
  const { data: workerStatus } = useLocalWorkerStatus(
    overview.data.some((agent) => dependsOnLocalWorker(agent.slug)),
  )

  if (overview.data.length === 0) {
    return <p className="text-muted-foreground">No agents yet.</p>
  }

  const departmentName = (id: string) =>
    departments.data.find((d) => d.id === id)?.name ?? "—"

  // The agent most worth a quick look right now: a failed one first, else
  // one that's actively running, else just the first in the list.
  const previewAgent =
    overview.data.find((a) => !isAgentHealthy(a)) ??
    overview.data.find((a) => a.status === "running") ??
    overview.data[0]
  const previewIndex = overview.data.findIndex((a) => a.id === previewAgent.id)

  return (
    <div className="flex flex-col gap-5">
      <ControlRoomHero agents={overview.data} />

      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-64 rounded-3xl" />}>
          <TodaysTimeline />
        </Suspense>
      </QueryErrorCard>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <QueryErrorCard>
          <Suspense fallback={<Skeleton className="h-56 rounded-3xl" />}>
            <YourPcCard />
          </Suspense>
        </QueryErrorCard>
        <QueryErrorCard>
          <Suspense fallback={<Skeleton className="h-56 rounded-3xl" />}>
            <CostUsageCard />
          </Suspense>
        </QueryErrorCard>
      </div>

      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <SurfaceCard className="flex-1 gap-0">
          <SurfaceCardHeader title="Agents" />
          {overview.data.map((agent, i) => (
            <AgentRow
              key={agent.id}
              agent={agent}
              departmentName={departmentName(agent.department_id)}
              runs={runsByAgent[i]}
              workerStatus={workerStatus}
            />
          ))}
        </SurfaceCard>
        <div className="lg:w-[340px] lg:flex-none">
          <AgentPreview
            agent={previewAgent}
            departmentName={departmentName(previewAgent.department_id)}
            mostRecentRun={runsByAgent[previewIndex]?.[0]}
            workerStatus={workerStatus}
          />
        </div>
      </div>

      <ControlsCard agents={overview.data} />

      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-64 rounded-3xl" />}>
          <DecisionsLogCard agents={overview.data} />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}

function ControlRoomFallback() {
  return (
    <div className="flex flex-col gap-5">
      <Skeleton className="min-h-[220px] rounded-3xl" />
      <Skeleton className="h-64 rounded-3xl" />
      <Skeleton className="h-96 rounded-3xl" />
    </div>
  )
}

/** Room = a future floor-plan/physical view of the agents, not built yet. */
function RoomPlaceholder() {
  return (
    <SurfaceCard className="min-h-[300px] items-center justify-center text-center">
      <p className="text-lg font-semibold text-rd-ink">Coming soon</p>
      <p className="max-w-sm text-sm text-muted-foreground">
        A room-style view of your agents is planned but not built yet — for now,
        switch back to Dashboard.
      </p>
    </SurfaceCard>
  )
}

function AgentsOverview() {
  const { view = "dashboard" } = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Agents</h1>
          <p className="text-muted-foreground">
            Status, today's timeline and controls for your agents
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <SegmentedControl<OverviewView>
            label="View"
            value={view}
            onChange={(next) =>
              navigate({
                search: { view: next === "dashboard" ? undefined : next },
              })
            }
            options={[
              { value: "dashboard", label: "Dashboard" },
              { value: "room", label: "Room" },
            ]}
          />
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
      {view === "room" ? (
        <RoomPlaceholder />
      ) : (
        <QueryErrorCard>
          <Suspense fallback={<ControlRoomFallback />}>
            <ControlRoomContent />
          </Suspense>
        </QueryErrorCard>
      )}
    </div>
  )
}

export const Route = createFileRoute("/_layout/agents/")({
  component: AgentsOverview,
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      {
        title: "Agents - Nexo",
      },
    ],
  }),
})
