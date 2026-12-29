import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskRow } from "@/components/Plan/TaskGroups"
import { SurfaceCard } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { formatWeekdayShort } from "@/lib/format"
import {
  dayLoadHours,
  LOAD_WARNING_HOURS,
  tasksForDate,
  weekDates,
} from "@/lib/planGroups"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

// Native HTML5 drag-and-drop (no DnD library is a project dependency yet)
// — the dragged task's id travels as plain text; a day column's own drop
// handler reschedules it by calling the same update-task mutation any
// other edit path uses.
const DRAG_MIME = "text/x-nexo-task-id"

function DayColumn({
  date,
  todayIso,
  tasks,
  isDragOver,
  onDragEnter,
  onDragLeave,
  onDrop,
}: {
  date: string
  todayIso: string
  tasks: TaskPublic[]
  isDragOver: boolean
  onDragEnter: () => void
  onDragLeave: () => void
  onDrop: (event: React.DragEvent<HTMLDivElement>) => void
}) {
  const dayTasks = tasksForDate(tasks, date)
  const isToday = date === todayIso
  const hours = dayLoadHours(tasks, date)
  const overloaded = hours > LOAD_WARNING_HOURS
  const day = Number(date.slice(8, 10))

  return (
    // Native HTML5 drag-and-drop target (a day column) — dragging is a
    // pointer-only convenience; every task stays rescheduleable from its
    // own edit dialog.
    // biome-ignore lint/a11y/noStaticElementInteractions: see comment above
    <div
      onDragOver={(event) => event.preventDefault()}
      onDragEnter={onDragEnter}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      className={cn(
        "flex min-h-40 flex-col gap-2 rounded-2xl p-2.5",
        isDragOver ? "bg-rd-plan-tint" : "bg-rd-surface-subtle",
      )}
    >
      <div className="flex items-center justify-between gap-1.5 px-1">
        <span
          className={cn(
            "text-[13px] font-semibold",
            isToday ? "text-rd-plan-strong" : "text-rd-ink-2",
          )}
        >
          {formatWeekdayShort(`${date}T00:00:00`)} {day}
        </span>
        {dayTasks.length > 0 && (
          <span className="text-[11px] text-rd-muted">{dayTasks.length}</span>
        )}
      </div>
      {/* biome-ignore lint/a11y/useSemanticElements: a native <meter> can't
       * host the custom gradient fill div this needs; role="meter" plus the
       * aria-value* attributes below cover the same semantics. */}
      <div
        role="meter"
        aria-label={`Estimated load for ${formatWeekdayShort(`${date}T00:00:00`)} ${day}`}
        aria-valuenow={hours}
        aria-valuemin={0}
        aria-valuemax={LOAD_WARNING_HOURS}
        className="mx-1 h-1.5 overflow-hidden rounded-full bg-rd-divider"
      >
        <div
          className={cn(
            "h-full rounded-full",
            overloaded ? "bg-rd-today-accent" : "bg-rd-plan-accent",
          )}
          style={{
            width: `${Math.min(100, (hours / LOAD_WARNING_HOURS) * 100)}%`,
          }}
        />
      </div>
      <div className="flex flex-col gap-1">
        {dayTasks.length === 0 ? (
          <p className="px-1 text-[12px] text-rd-muted">Nothing due</p>
        ) : (
          dayTasks.map((task) => (
            <div key={task.id} className="rounded-xl bg-rd-surface px-1">
              <TaskRow
                task={task}
                draggable
                onDragStart={(event) => {
                  event.dataTransfer.setData(DRAG_MIME, task.id)
                  event.dataTransfer.effectAllowed = "move"
                }}
              />
            </div>
          ))
        )}
      </div>
    </div>
  )
}

/** Plan's default view (docs/design/ui-guidelines.md's Plan section): seven
 * day columns, today highlighted, a per-day load bar, and drag-and-drop
 * between days (NoDateList is the other drop target, for clearing a date). */
export function WeekColumns({
  tasks,
  selectedIso,
  todayIso,
}: {
  tasks: TaskPublic[]
  selectedIso: string
  todayIso: string
}) {
  const [dragOverDate, setDragOverDate] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const reschedule = useMutation({
    mutationFn: ({ id, due_date }: { id: string; due_date: string }) =>
      TasksService.updateTask({ path: { id }, body: { due_date } }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  })

  const dates = weekDates(selectedIso)

  return (
    <SurfaceCard>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-7">
        {dates.map((date) => (
          <DayColumn
            key={date}
            date={date}
            todayIso={todayIso}
            tasks={tasks}
            isDragOver={dragOverDate === date}
            onDragEnter={() => setDragOverDate(date)}
            onDragLeave={() =>
              setDragOverDate((current) => (current === date ? null : current))
            }
            onDrop={(event) => {
              event.preventDefault()
              setDragOverDate(null)
              const id = event.dataTransfer.getData(DRAG_MIME)
              if (id) reschedule.mutate({ id, due_date: date })
            }}
          />
        ))}
      </div>
    </SurfaceCard>
  )
}
