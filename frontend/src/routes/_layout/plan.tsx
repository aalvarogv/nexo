import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { ListChecks } from "lucide-react"
import { Suspense } from "react"
import { z } from "zod"

import type { TaskPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import PendingTasks from "@/components/Pending/PendingTasks"
import { DaySummary } from "@/components/Plan/DaySummary"
import { MiniMonthCalendar } from "@/components/Plan/MiniMonthCalendar"
import { MonthGrid } from "@/components/Plan/MonthGrid"
import { NoDateList } from "@/components/Plan/NoDateList"
import { QuickAddTask } from "@/components/Plan/QuickAddTask"
import { SelectedTaskPanel } from "@/components/Plan/SelectedTaskPanel"
import {
  CompletedThisWeek,
  TaskGroupSection,
} from "@/components/Plan/TaskGroups"
import { WeekColumns } from "@/components/Plan/WeekColumns"
import { WeekHero } from "@/components/Plan/WeekHero"
import { WeekOverviewCard } from "@/components/Plan/WeekOverviewCard"
import { SegmentedControl } from "@/components/ui/segmented-control"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import {
  completedThisWeek,
  groupTasksByDueDate,
  isValidIsoDate,
  toLocalIsoDate,
  weekHeroStats,
} from "@/lib/planGroups"

const PLAN_VIEWS = ["week", "list", "month"] as const
type PlanView = (typeof PLAN_VIEWS)[number]

// Which day the week strip and day summary focus on; absent = today. A
// shape-only match (e.g. "2026-13-40") still fails isValidIsoDate and falls
// back to undefined, same as a malformed string. `view` picks Plan's main
// layout (default Week); `task` opens the sidebar's Selected task panel —
// set from here or deep-linked from Inbox's "Task · <date>" chip.
const searchSchema = z.object({
  date: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/)
    .refine(isValidIsoDate)
    .optional()
    .catch(undefined),
  view: z.enum(PLAN_VIEWS).optional().catch(undefined),
  task: z.string().uuid().optional().catch(undefined),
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

const VIEW_LABELS: Record<PlanView, string> = {
  week: "Week",
  list: "List",
  month: "Month",
}

function ViewSwitcher({ view }: { view: PlanView }) {
  const navigate = useNavigate({ from: "/plan" })
  return (
    <SegmentedControl
      label="Plan view"
      value={view}
      onChange={(next) =>
        navigate({
          search: (prev) => ({
            ...prev,
            view: next === "week" ? undefined : next,
          }),
          replace: true,
        })
      }
      options={PLAN_VIEWS.map((candidate) => ({
        value: candidate,
        label: VIEW_LABELS[candidate],
      }))}
    />
  )
}

function PlanContent({ view }: { view: PlanView }) {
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

  const stats = weekHeroStats(tasks.data, selectedIso, todayIso)

  return (
    <div className="flex flex-col gap-5">
      <WeekHero stats={stats} todayIso={todayIso} selectedIso={selectedIso} />
      <WeekOverviewCard stats={stats} />
      {view === "month" ? (
        <MonthGrid
          monthAnchorIso={selectedIso}
          todayIso={todayIso}
          tasks={tasks.data}
        />
      ) : view === "list" ? (
        <PlanListView tasks={tasks.data} todayIso={todayIso} />
      ) : (
        <>
          <DaySummary
            selectedIso={selectedIso}
            todayIso={todayIso}
            tasks={tasks.data}
          />
          <WeekColumns
            tasks={tasks.data}
            selectedIso={selectedIso}
            todayIso={todayIso}
          />
        </>
      )}
    </div>
  )
}

function PlanListView({
  tasks,
  todayIso,
}: {
  tasks: TaskPublic[]
  todayIso: string
}) {
  const groups = groupTasksByDueDate(tasks, todayIso)
  const completed = completedThisWeek(tasks, todayIso)

  return (
    <div className="flex flex-col gap-5">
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

function PlanSidebar({ view }: { view: PlanView }) {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const { date, task: taskId } = Route.useSearch()
  const todayIso = toLocalIsoDate(new Date())
  const selectedTask = tasks.data.find((t) => t.id === taskId)

  return (
    <div className="flex flex-col gap-5">
      {selectedTask && <SelectedTaskPanel task={selectedTask} />}
      <MiniMonthCalendar
        monthAnchorIso={date ?? todayIso}
        todayIso={todayIso}
        tasks={tasks.data}
      />
      {/* Week's own drag-and-drop target for clearing a date — List and
       * Month already show dateless tasks their own way (a "No date" group,
       * or simply not on the grid), so showing it there too would just be
       * the same tasks listed twice on one page. */}
      {view === "week" && <NoDateList tasks={tasks.data} />}
    </div>
  )
}

function Plan() {
  const { view } = Route.useSearch()

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Plan</h1>
          <p className="text-muted-foreground">Create and manage your tasks</p>
        </div>
        <ViewSwitcher view={view ?? "week"} />
      </div>
      <QuickAddTask />
      <QueryErrorCard>
        <Suspense fallback={<PendingTasks />}>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_320px]">
            <PlanContent view={view ?? "week"} />
            <PlanSidebar view={view ?? "week"} />
          </div>
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
