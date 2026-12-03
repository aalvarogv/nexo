import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Suspense } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { MetricCard, MetricCardSkeleton } from "@/components/Common/MetricCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"
import { DueDateBadge } from "./DueDateBadge"

function getTasksQueryOptions() {
  return {
    queryFn: async () =>
      (await TasksService.readTasks({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["tasks"],
  }
}

function isDueTodayOrOverdue(task: TaskPublic, todayIso: string) {
  return !task.is_completed && !!task.due_date && task.due_date <= todayIso
}

function TaskRow({ task }: { task: TaskPublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: (is_completed: boolean) =>
      TasksService.updateTask({
        path: { id: task.id },
        body: { is_completed },
      }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
  })

  return (
    <div className="flex items-center gap-3">
      <Checkbox
        checked={task.is_completed}
        onCheckedChange={(checked) => mutation.mutate(checked === true)}
        aria-label={`Mark "${task.title}" as completed`}
      />
      <span className="flex-1 truncate">{task.title}</span>
      <DueDateBadge dueDate={task.due_date} isCompleted={task.is_completed} />
    </div>
  )
}

function TodayTasksContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const todayIso = new Date().toISOString().slice(0, 10)
  const dueTasks = tasks.data.filter((task) =>
    isDueTodayOrOverdue(task, todayIso),
  )
  const overdueTasks = dueTasks.filter((task) => task.due_date! < todayIso)
  const completedCount = tasks.data.filter((task) => task.is_completed).length

  return (
    <div className="flex flex-col gap-4">
      <MetricCard
        domain="tasks"
        label="Tasks today"
        value={completedCount}
        suffix={` / ${tasks.data.length}`}
        context={
          overdueTasks.length > 0
            ? `${overdueTasks.length} overdue`
            : "Nothing overdue"
        }
      />
      {dueTasks.length === 0 ? (
        <p className="text-muted-foreground text-sm">Nothing due today. 🎉</p>
      ) : (
        <div className={cn("flex flex-col gap-3")}>
          {dueTasks.map((task) => (
            <TaskRow key={task.id} task={task} />
          ))}
        </div>
      )}
    </div>
  )
}

function TodayTasksFallback() {
  return (
    <div className="flex flex-col gap-4">
      <MetricCardSkeleton withIcon={false} />
      <div className="flex flex-col gap-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <div key={index} className="flex items-center gap-3">
            <Skeleton className="size-4" />
            <Skeleton className="h-4 flex-1" />
          </div>
        ))}
      </div>
    </div>
  )
}

export function TodayTasks() {
  return (
    <div className="flex flex-col gap-2">
      <Link
        to="/tasks"
        className="text-sm font-medium text-muted-foreground hover:text-foreground"
      >
        Tasks due today
      </Link>
      <QueryErrorCard>
        <Suspense fallback={<TodayTasksFallback />}>
          <TodayTasksContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
