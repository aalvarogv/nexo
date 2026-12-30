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
import { OneScreenPage, ScrollCard } from "@/components/Layout/OneScreenPage"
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
    <>
      <div className="shrink-0" data-testid="control-room-hero">
        <ControlRoomHero agents={overview.data} />
      </div>

      <div className="shrink-0" data-testid="todays-timeline">
        <QueryErrorCard>
          <Suspense fallback={<Skeleton className="h-40 rounded-3xl" />}>
            <TodaysTimeline />
          </Suspense>
        </QueryErrorCard>
      </div>

      <div className="grid min-h-0 grid-cols-1 gap-3.5 desk:grid-cols-[1fr_360px]">
        <ScrollCard
          header={<SurfaceCardHeader title="Agents" />}
          data-testid="agents-list"
        >
          <ul className="flex flex-col gap-0">
            {overview.data.map((agent, i) => (
              <li key={agent.id}>
                <AgentRow
                  agent={agent}
                  departmentName={departmentName(agent.department_id)}
                  runs={runsByAgent[i]}
                  workerStatus={workerStatus}
                />
              </li>
            ))}
          </ul>
        </ScrollCard>

        <div
          className="rd-scroll-thin flex min-h-0 flex-col gap-3.5 overflow-y-auto"
          data-testid="agents-sidebar"
        >
          <AgentPreview
            agent={previewAgent}
            departmentName={departmentName(previewAgent.department_id)}
            mostRecentRun={runsByAgent[previewIndex]?.[0]}
            workerStatus={workerStatus}
          />
          <QueryErrorCard>
            <Suspense fallback={<Skeleton className="h-40 rounded-3xl" />}>
              <YourPcCard />
            </Suspense>
          </QueryErrorCard>
          <QueryErrorCard>
            <Suspense fallback={<Skeleton className="h-40 rounded-3xl" />}>
              <CostUsageCard />
            </Suspense>
          </QueryErrorCard>
          <ControlsCard agents={overview.data} />
          <QueryErrorCard>
            <Suspense fallback={<Skeleton className="h-64 rounded-3xl" />}>
              <DecisionsLogCard agents={overview.data} />
            </Suspense>
          </QueryErrorCard>
        </div>
      </div>
    </>
  )
}

function ControlRoomFallback() {
  return (
    <div className="flex flex-col gap-3.5">
      <Skeleton className="min-h-[190px] rounded-3xl" />
      <Skeleton className="h-40 rounded-3xl" />
      <Skeleton className="h-96 rounded-3xl" />
    </div>
  )
}

/** Room = a future floor-plan/physical view of the agents, not built yet
 * (docs/design/ui-review-decisions.md "Agents": explicitly a "Coming
 * soon" placeholder this round, unlike the foundations rule's default). */
function RoomPlaceholder() {
  return (
    <SurfaceCard className="h-full items-center justify-center text-center">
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
    <OneScreenPage
      title="Agents"
      subline="Status, today's timeline and controls for your agents"
      controls={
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
      }
      gridClassName={
        view === "room"
          ? "desk:grid-rows-[minmax(0,1fr)]"
          : "desk:grid-rows-[auto_auto_minmax(0,1fr)]"
      }
    >
      {view === "room" ? (
        <RoomPlaceholder />
      ) : (
        <QueryErrorCard>
          <Suspense fallback={<ControlRoomFallback />}>
            <ControlRoomContent />
          </Suspense>
        </QueryErrorCard>
      )}
    </OneScreenPage>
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
