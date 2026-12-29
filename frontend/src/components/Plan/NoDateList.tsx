import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskRow } from "@/components/Plan/TaskGroups"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { tasksWithNoDate } from "@/lib/planGroups"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

const DRAG_MIME = "text/x-nexo-task-id"

/** Sidebar's dateless backlog — also a drag source (onto a day column) and
 * a drop target (dropping a dated task here clears its due_date). */
export function NoDateList({ tasks }: { tasks: TaskPublic[] }) {
  const [dragOver, setDragOver] = useState(false)
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const clearDate = useMutation({
    mutationFn: (id: string) =>
      TasksService.updateTask({ path: { id }, body: { due_date: null } }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  })

  const noDateTasks = tasksWithNoDate(tasks)

  return (
    <SurfaceCard
      className={cn(dragOver && "bg-rd-plan-tint")}
      onDragOver={(event) => event.preventDefault()}
      onDragEnter={() => setDragOver(true)}
      onDragLeave={() => setDragOver(false)}
      onDrop={(event) => {
        event.preventDefault()
        setDragOver(false)
        const id = event.dataTransfer.getData(DRAG_MIME)
        if (id) clearDate.mutate(id)
      }}
    >
      <SurfaceCardHeader
        title="No date"
        trailing={
          noDateTasks.length > 0 ? (
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {noDateTasks.length}
            </span>
          ) : undefined
        }
      />
      {noDateTasks.length === 0 ? (
        <p className="py-3 text-sm text-rd-muted">
          Nothing dateless — drag a task here to clear its date.
        </p>
      ) : (
        noDateTasks.map((task) => (
          <TaskRow
            key={task.id}
            task={task}
            draggable
            onDragStart={(event) => {
              event.dataTransfer.setData(DRAG_MIME, task.id)
              event.dataTransfer.effectAllowed = "move"
            }}
          />
        ))
      )}
    </SurfaceCard>
  )
}
