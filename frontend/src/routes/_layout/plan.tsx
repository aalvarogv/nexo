import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { ListChecks } from "lucide-react"
import { Suspense } from "react"
import { z } from "zod"

import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import PendingTasks from "@/components/Pending/PendingTasks"
import { DaySummary } from "@/components/Plan/DaySummary"
import { QuickAddTask } from "@/components/Plan/QuickAddTask"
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
  isValidIsoDate,
  toLocalIsoDate,
  weekHeroStats,
} from "@/lib/planGroups"

// Which day the week strip and day summary focus on; absent = today. A
// shape-only match (e.g. "2026-13-40") still fails isValidIsoDate and
// falls back to undefined, same as a malformed string.
const searchSchema = z.object({
  date: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/)
    .refine(isValidIsoDate)
    .optional()
    .catch(undefined),
})

export const Route = createFileRoute("/_layout/plan")({
  component: Plan,
  validateSearch: searchSchema,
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
  const { date } = Route.useSearch()
  const todayIso = toLocalIsoDate(new Date())
  const selectedIso = date ?? todayIso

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
  const stats = weekHeroStats(tasks.data, selectedIso, todayIso)

  return (
    <div className="flex flex-col gap-5">
      <WeekHero stats={stats} todayIso={todayIso} selectedIso={selectedIso} />
      <DaySummary
        selectedIso={selectedIso}
        todayIso={todayIso}
        tasks={tasks.data}
      />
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
      <QuickAddTask />
      <QueryErrorCard>
        <Suspense fallback={<PendingTasks />}>
          <PlanContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
