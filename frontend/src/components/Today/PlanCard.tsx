import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Suspense } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { DueDateBadge } from "@/components/Tasks/DueDateBadge"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import { toLocalIsoDate } from "@/lib/planGroups"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

// Unlike the hero's denominator (which must count a completed overdue task
// to get an honest ratio), this list is a to-do list: a task completed on
// an earlier day has nothing left to do today, and `due_date <= today`
// alone would otherwise keep it here forever, every day after it's done.
function onTodaysPlan(task: TaskPublic, todayIso: string): boolean {
  if (!task.due_date || task.due_date > todayIso) return false
  return task.is_completed ? task.due_date === todayIso : true
}

function PlanRow({ task }: { task: TaskPublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: (is_completed: boolean) =>
      TasksService.updateTask({
        path: { id: task.id },
        body: { is_completed },
      }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  })

  return (
    <div className="flex min-h-[50px] items-center gap-3.5 border-t border-rd-divider">
      <Checkbox
        checked={task.is_completed}
        onCheckedChange={(checked) => mutation.mutate(checked === true)}
        aria-label={`Mark "${task.title}" as completed`}
      />
      <span
        className={cn(
          "min-w-0 flex-1 truncate text-sm",
          task.is_completed ? "text-rd-done line-through" : "text-rd-ink",
        )}
      >
        {task.title}
      </span>
      <DueDateBadge dueDate={task.due_date} isCompleted={task.is_completed} />
    </div>
  )
}

function PlanCardContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const todayIso = toLocalIsoDate(new Date())
  const dueTasks = tasks.data
    .filter((task) => onTodaysPlan(task, todayIso))
    .sort((a, b) => (a.due_date ?? "").localeCompare(b.due_date ?? ""))

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Today's plan"
        trailing={
          <Link to="/plan" className="text-[13px] text-rd-muted">
            Open plan
          </Link>
        }
      />
      {dueTasks.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">Nothing due today.</p>
      ) : (
        dueTasks.map((task) => <PlanRow key={task.id} task={task} />)
      )}
    </SurfaceCard>
  )
}

function PlanCardFallback() {
  return <Skeleton className="h-64 rounded-3xl" />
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
