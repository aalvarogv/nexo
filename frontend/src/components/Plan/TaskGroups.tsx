import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskActionsMenu } from "@/components/Tasks/TaskActionsMenu"
import { Checkbox } from "@/components/ui/checkbox"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import type { TaskGroup } from "@/lib/planGroups"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

export function TaskRow({
  task,
  readOnly = false,
}: {
  task: TaskPublic
  /** Hides edit/delete — the day it's shown for is in the past (§6 "Day summary"). */
  readOnly?: boolean
}) {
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
    <div
      data-testid="task-row"
      className="flex min-h-[50px] items-center gap-3.5 border-t border-rd-divider"
    >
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
      {task.due_time ? (
        <span className="text-[13px] font-medium text-rd-muted">
          {task.due_time.slice(0, 5)}
        </span>
      ) : null}
      {readOnly ? null : <TaskActionsMenu task={task} />}
    </div>
  )
}

export function TaskGroupSection({ group }: { group: TaskGroup }) {
  const isOverdue = group.label === "Overdue"
  return (
    <section data-testid="task-group" aria-label={group.label}>
      <SurfaceCard
        className={
          isOverdue
            ? "border border-destructive/25 bg-destructive/5"
            : undefined
        }
      >
        <SurfaceCardHeader
          title={
            <span className={isOverdue ? "text-destructive" : undefined}>
              {group.label}
            </span>
          }
          trailing={
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {group.tasks.length}
            </span>
          }
        />
        {group.tasks.map((task) => (
          <TaskRow key={task.id} task={task} />
        ))}
      </SurfaceCard>
    </section>
  )
}

export function CompletedThisWeek({ tasks }: { tasks: TaskPublic[] }) {
  const [open, setOpen] = useState(false)

  if (tasks.length === 0) return null

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="self-start rounded-full bg-rd-surface px-4 py-2.5 text-[13px] font-medium text-rd-ink-2"
        aria-expanded={open}
      >
        {open ? "Hide" : "Show"} {tasks.length} completed this week
      </button>
      {open ? (
        <SurfaceCard>
          {tasks.map((task) => (
            <TaskRow key={task.id} task={task} />
          ))}
        </SurfaceCard>
      ) : null}
    </div>
  )
}
