import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Suspense, useState } from "react"

import { AgentsService } from "@/client"
import { statsColumns } from "@/components/Agents/statsColumns"
import { DataTable } from "@/components/Common/DataTable"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"

const ALL_DEPARTMENTS = "all"

function departmentsQueryOptions() {
  return {
    queryKey: ["agents", "departments"],
    queryFn: async () => (await AgentsService.readDepartments()).data,
  }
}

function statsQueryOptions(periodDays: number, departmentId: string) {
  return {
    queryKey: ["agents", "stats", periodDays, departmentId],
    queryFn: async () =>
      (
        await AgentsService.readAgentsStats({
          query: {
            period_days: periodDays,
            department_id:
              departmentId === ALL_DEPARTMENTS ? undefined : departmentId,
          },
        })
      ).data,
  }
}

function StatsTableContent({
  periodDays,
  departmentId,
}: {
  periodDays: number
  departmentId: string
}) {
  const { data: stats } = useSuspenseQuery(
    statsQueryOptions(periodDays, departmentId),
  )

  if (stats.data.length === 0) {
    return <p className="text-muted-foreground">No agents to show.</p>
  }

  return <DataTable columns={statsColumns} data={stats.data} />
}

function AgentsStats() {
  const { data: departments } = useSuspenseQuery(departmentsQueryOptions())
  const [periodDays, setPeriodDays] = useState(7)
  const [departmentId, setDepartmentId] = useState(ALL_DEPARTMENTS)

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Agent stats</h1>
        <p className="text-muted-foreground">
          Activity, success rate and staleness across every agent
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Tabs
          value={String(periodDays)}
          onValueChange={(value) => setPeriodDays(Number(value))}
        >
          <TabsList>
            <TabsTrigger value="7">7 days</TabsTrigger>
            <TabsTrigger value="30">30 days</TabsTrigger>
          </TabsList>
        </Tabs>

        <Select value={departmentId} onValueChange={setDepartmentId}>
          <SelectTrigger className="w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL_DEPARTMENTS}>All departments</SelectItem>
            {departments.data.map((department) => (
              <SelectItem key={department.id} value={department.id}>
                {department.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-64 w-full" />}>
          <StatsTableContent
            periodDays={periodDays}
            departmentId={departmentId}
          />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/agents/stats")({
  component: AgentsStats,
  head: () => ({
    meta: [
      {
        title: "Agent stats - Nexo",
      },
    ],
  }),
})
