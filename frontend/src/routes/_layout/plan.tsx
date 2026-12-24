import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { ListChecks } from "lucide-react"
import { Suspense } from "react"

import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import PendingTasks from "@/components/Pending/PendingTasks"
import {
  CompletedThisWeek,
  TaskGroupSection,
} from "@/components/Plan/TaskGroups"
import { WeekHero } from "@/components/Plan/WeekHero"
import AddTask from "@/components/Tasks/AddTask"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import {
  completedThisWeek,
  groupTasksByDueDate,
  toLocalIsoDate,
  weekHeroStats,
} from "@/lib/planGroups"

export const Route = createFileRoute("/_layout/plan")({
  component: Plan,
  head: () => ({
    meta: [
      {
        title: "Plan - Nexo",
      },
    ],
  }),
})

function PlanContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const todayIso = toLocalIsoDate(new Date())

  if (tasks.data.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <ListChecks className="h-8 w-8 text-muted-foreground" />
        </div>
        <h3 className="text-lg font-semibold">You don't have any tasks yet</h3>
        <p className="text-muted-foreground">Add a new task to get started</p>
      </div>
    )
  }

  const groups = groupTasksByDueDate(tasks.data, todayIso)
  const completed = completedThisWeek(tasks.data, todayIso)
  const stats = weekHeroStats(tasks.data, todayIso)

  return (
    <div className="flex flex-col gap-5">
      <WeekHero stats={stats} todayIso={todayIso} />
      {groups.length === 0 && completed.length === 0 && (
        <p className="text-center text-muted-foreground py-6">
          Nothing due, and nothing completed in the last 7 days.
        </p>
      )}
      {groups.map((group) => (
        <TaskGroupSection key={group.label} group={group} />
      ))}
      <CompletedThisWeek tasks={completed} />
    </div>
  )
}

function Plan() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Plan</h1>
          <p className="text-muted-foreground">Create and manage your tasks</p>
        </div>
        <AddTask />
      </div>
      <QueryErrorCard>
        <Suspense fallback={<PendingTasks />}>
          <PlanContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
