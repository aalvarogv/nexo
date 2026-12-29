import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { ChevronLeft, ChevronRight, ListChecks } from "lucide-react"
import { Suspense } from "react"
import { z } from "zod"

import type { TaskPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { OneScreenPage } from "@/components/Layout/OneScreenPage"
import PendingTasks from "@/components/Pending/PendingTasks"
import { MiniMonthCalendar } from "@/components/Plan/MiniMonthCalendar"
import { MonthGrid } from "@/components/Plan/MonthGrid"
import { NoDateList } from "@/components/Plan/NoDateList"
import { PriorityLegend } from "@/components/Plan/PriorityLegend"
import { QuickAddTask } from "@/components/Plan/QuickAddTask"
import { SelectedTaskPanel } from "@/components/Plan/SelectedTaskPanel"
import {
  CompletedThisWeek,
  TaskGroupSection,
} from "@/components/Plan/TaskGroups"
import { WeekColumns } from "@/components/Plan/WeekColumns"
import { SegmentedControl } from "@/components/ui/segmented-control"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import { formatDayMonth } from "@/lib/format"
import {
  completedThisWeek,
  groupTasksByDueDate,
  isoWeekNumber,
  isValidIsoDate,
  shiftIsoDate,
  startOfWeek,
  toLocalIsoDate,
  weekDates,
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

/** Search for `/plan`; omit `date` entirely when it lands back on today. */
function dateSearch(date: string, todayIso: string) {
  return { date: date === todayIso ? undefined : date }
}

/** `‹ This week ›` — prev/next week, and a middle jump back to the current
 * one when looking at a different week (docs/design/ui-review-decisions.md
 * fix pass, "Plan" title row). */
function WeekNav({
  selectedIso,
  todayIso,
}: {
  selectedIso: string
  todayIso: string
}) {
  const isCurrentWeek = startOfWeek(selectedIso) === startOfWeek(todayIso)
  return (
    <div className="flex items-center gap-1">
      <Link
        to="/plan"
        search={dateSearch(shiftIsoDate(selectedIso, -7), todayIso)}
        replace
        aria-label="Previous week"
        className="flex size-9 items-center justify-center rounded-full bg-rd-surface-subtle text-rd-ink-2"
      >
        <ChevronLeft className="size-4" />
      </Link>
      {isCurrentWeek ? (
        <span className="px-2 text-sm font-medium text-rd-muted">
          This week
        </span>
      ) : (
        <Link
          to="/plan"
          search={{ date: undefined }}
          replace
          aria-label="Jump to this week"
          className="px-2 text-sm font-medium text-rd-plan-strong underline-offset-2 hover:underline"
        >
          This week
        </Link>
      )}
      <Link
        to="/plan"
        search={dateSearch(shiftIsoDate(selectedIso, 7), todayIso)}
        replace
        aria-label="Next week"
        className="flex size-9 items-center justify-center rounded-full bg-rd-surface-subtle text-rd-ink-2"
      >
        <ChevronRight className="size-4" />
      </Link>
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
  const navigate = useNavigate({ from: "/plan" })
  const groups = groupTasksByDueDate(tasks, todayIso)
  const completed = completedThisWeek(tasks, todayIso)
  const onSelectTask = (id: string) =>
    navigate({ search: (prev) => ({ ...prev, task: id }) })

  return (
    <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto rounded-3xl">
      <div className="flex flex-col gap-3.5">
        {groups.length === 0 && completed.length === 0 && (
          <p className="py-6 text-center text-rd-muted">
            Nothing due, and nothing completed in the last 7 days.
          </p>
        )}
        {groups.map((group) => (
          <TaskGroupSection
            key={group.label}
            group={group}
            onSelectTask={onSelectTask}
          />
        ))}
        <CompletedThisWeek tasks={completed} />
      </div>
    </div>
  )
}

function PlanBoard({
  view,
  tasks,
  selectedIso,
  todayIso,
}: {
  view: PlanView
  tasks: TaskPublic[]
  selectedIso: string
  todayIso: string
}) {
  if (tasks.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-2 rounded-3xl bg-rd-surface text-center">
        <div className="rounded-full bg-rd-surface-subtle p-4">
          <ListChecks className="size-8 text-rd-muted" />
        </div>
        <h2 className="text-lg font-semibold text-rd-ink">
          You don't have any tasks yet
        </h2>
        <p className="text-rd-muted">Add one above to get started</p>
      </div>
    )
  }

  if (view === "month") {
    return (
      <MonthGrid
        monthAnchorIso={selectedIso}
        todayIso={todayIso}
        tasks={tasks}
      />
    )
  }
  if (view === "list") {
    return <PlanListView tasks={tasks} todayIso={todayIso} />
  }
  return (
    <WeekColumns tasks={tasks} selectedIso={selectedIso} todayIso={todayIso} />
  )
}

function PlanSidebar({
  view,
  tasks,
  selectedIso,
  todayIso,
  selectedTask,
}: {
  view: PlanView
  tasks: TaskPublic[]
  selectedIso: string
  todayIso: string
  selectedTask?: TaskPublic
}) {
  return (
    <div className="relative flex min-h-0 flex-col gap-3">
      {selectedTask && <SelectedTaskPanel task={selectedTask} />}
      <div className="flex justify-center">
        <MiniMonthCalendar
          monthAnchorIso={selectedIso}
          todayIso={todayIso}
          selectedIso={selectedIso}
          tasks={tasks}
        />
      </div>
      {/* Week's own drag-and-drop target for clearing a date — List and
       * Month already show dateless tasks their own way (a "No date" group,
       * or simply not on the grid), so showing it there too would just be
       * the same tasks listed twice on one page. */}
      {view === "week" && <NoDateList tasks={tasks} />}
      <PriorityLegend />
    </div>
  )
}

function PlanContent({ view }: { view: PlanView }) {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const { date, task: taskId } = Route.useSearch()
  const todayIso = toLocalIsoDate(new Date())
  const selectedIso = date ?? todayIso
  const selectedTask = tasks.data.find((t) => t.id === taskId)

  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 gap-3.5 desk:grid-cols-[1fr_300px] desk:grid-rows-[1fr]">
      <PlanBoard
        view={view}
        tasks={tasks.data}
        selectedIso={selectedIso}
        todayIso={todayIso}
      />
      <PlanSidebar
        view={view}
        tasks={tasks.data}
        selectedIso={selectedIso}
        todayIso={todayIso}
        selectedTask={selectedTask}
      />
    </div>
  )
}

function PlanSubline() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const { date } = Route.useSearch()
  const todayIso = toLocalIsoDate(new Date())
  const selectedIso = date ?? todayIso
  const stats = weekHeroStats(tasks.data, selectedIso, todayIso)
  const dates = weekDates(selectedIso)
  const range = `${formatDayMonth(`${dates[0]}T00:00:00`)} – ${formatDayMonth(`${dates[6]}T00:00:00`)}`

  return (
    <>
      Week {isoWeekNumber(selectedIso)} · {range} · {stats.total} tasks,{" "}
      {stats.done} done
    </>
  )
}

function Plan() {
  const { view } = Route.useSearch()

  return (
    <OneScreenPage
      title="Plan"
      subline={
        <QueryErrorCard>
          <Suspense fallback={<>&nbsp;</>}>
            <PlanSubline />
          </Suspense>
        </QueryErrorCard>
      }
      controls={
        <>
          <WeekNavFromSearch />
          <ViewSwitcher view={view ?? "week"} />
        </>
      }
      gridClassName="desk:grid-rows-[auto_minmax(0,1fr)]"
    >
      <div className="shrink-0 rounded-3xl bg-rd-surface p-4 md:p-[22px]">
        <QuickAddTask />
      </div>
      <QueryErrorCard>
        <Suspense fallback={<PendingTasks />}>
          <PlanContent view={view ?? "week"} />
        </Suspense>
      </QueryErrorCard>
    </OneScreenPage>
  )
}

function WeekNavFromSearch() {
  const { date } = Route.useSearch()
  const todayIso = toLocalIsoDate(new Date())
  return <WeekNav selectedIso={date ?? todayIso} todayIso={todayIso} />
}
