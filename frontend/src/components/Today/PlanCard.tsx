import { useSuspenseQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { ArrowRight } from "lucide-react"
import { Suspense } from "react"

import type { TaskPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { ScrollCard } from "@/components/Layout/OneScreenPage"
import { TaskRow } from "@/components/Plan/TaskGroups"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCardHeader } from "@/components/ui/surface-card"
import { useQuickAddTask } from "@/hooks/useQuickAddTask"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import { toLocalIsoDate } from "@/lib/planGroups"

// Unlike the hero's denominator (which must count a completed overdue task
// to get an honest ratio), this list is a to-do list: a task completed on
// an earlier day has nothing left to do today, and `due_date <= today`
// alone would otherwise keep it here forever, every day after it's done.
function onTodaysPlan(task: TaskPublic, todayIso: string): boolean {
  if (!task.due_date || task.due_date > todayIso) return false
  return task.is_completed ? task.due_date === todayIso : true
}

/**
 * Natural-language capture, inline at the top of Today's plan card — the
 * only add path on Today, the separate Capture card is removed
 * (docs/design/ui-review-decisions.md fix pass, "Today"). Shares its
 * parser and submit logic with Plan's own quick-add box.
 */
function TodayQuickAdd() {
  const { value, setValue, parsed, preview, submit, isPending } =
    useQuickAddTask()

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    submit()
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-1.5">
      <div className="flex gap-2">
        <Input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Quick add — e.g. dentist tue 16:00"
          aria-label="Quick add a task"
          className="flex-1"
        />
        <Button
          type="submit"
          size="icon"
          variant="outline"
          disabled={!value.trim() || isPending}
          aria-label="Add task"
        >
          <ArrowRight />
        </Button>
      </div>
      {parsed && (parsed.dueDate || parsed.dueTime || parsed.recurrence) && (
        <p className="pl-1 text-xs text-rd-muted">
          {parsed.title ? `${parsed.title} · ` : ""}
          {preview}
        </p>
      )}
    </form>
  )
}

function PlanCardContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const todayIso = toLocalIsoDate(new Date())
  const dueTasks = tasks.data
    .filter((task) => onTodaysPlan(task, todayIso))
    .sort((a, b) => (a.due_date ?? "").localeCompare(b.due_date ?? ""))

  return (
    <ScrollCard
      className="h-full"
      header={
        <div className="flex flex-col gap-3">
          <SurfaceCardHeader
            title="Today's plan"
            trailing={
              <Link to="/plan" className="text-[13px] text-rd-muted">
                Open plan
              </Link>
            }
          />
          <TodayQuickAdd />
        </div>
      }
    >
      {dueTasks.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">Nothing due today.</p>
      ) : (
        dueTasks.map((task) => <TaskRow key={task.id} task={task} />)
      )}
    </ScrollCard>
  )
}

function PlanCardFallback() {
  return <Skeleton className="h-full rounded-3xl" />
}

export function PlanCard() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<PlanCardFallback />}>
        <PlanCardContent />
      </Suspense>
    </QueryErrorCard>
  )
}
