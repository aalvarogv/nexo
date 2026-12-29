import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskRow } from "@/components/Plan/TaskGroups"
import { TintCardHeader } from "@/components/ui/tint-card"
import useCustomToast from "@/hooks/useCustomToast"
import { tasksWithNoDate } from "@/lib/planGroups"
import { sectionTintClasses } from "@/lib/sections"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

const DRAG_MIME = "text/x-nexo-task-id"

/** Sidebar's dateless backlog — the light tint card (ADR 0021), fills the
 * rest of the sidebar's height and scrolls inside. Also a drag source
 * (onto a day column) and a drop target (dropping a dated task here clears
 * its due_date). */
export function NoDateList({ tasks }: { tasks: TaskPublic[] }) {
  const [dragOver, setDragOver] = useState(false)
  const navigate = useNavigate({ from: "/plan" })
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
    // Native HTML5 drag-and-drop target, same as a WeekColumns day column
    // — dragging is a pointer-only convenience, every task stays
    // rescheduleable from its own edit dialog.
    // biome-ignore lint/a11y/noStaticElementInteractions: see comment above
    <div
      data-slot="no-date-list"
      data-testid="no-date-list"
      className={cn(
        "flex min-h-0 flex-1 flex-col overflow-hidden rounded-3xl p-4",
        sectionTintClasses("plan"),
        dragOver && "ring-2 ring-rd-plan-accent",
      )}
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
      <TintCardHeader
        title="No date"
        trailing={
          noDateTasks.length > 0 ? (
            <span className="rounded-full bg-white/60 px-2.5 py-1 text-xs font-semibold text-rd-plan-strong">
              {noDateTasks.length}
            </span>
          ) : undefined
        }
      />
      <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto">
        {noDateTasks.length === 0 ? (
          <p className="py-3 text-sm text-rd-plan-strong/70">
            Nothing dateless — drag a task here to clear its date.
          </p>
        ) : (
          noDateTasks.map((task) => (
            <TaskRow
              key={task.id}
              task={task}
              draggable
              onSelect={() =>
                navigate({ search: (prev) => ({ ...prev, task: task.id }) })
              }
              onDragStart={(event) => {
                event.dataTransfer.setData(DRAG_MIME, task.id)
                event.dataTransfer.effectAllowed = "move"
              }}
            />
          ))
        )}
      </div>
    </div>
  )
}
