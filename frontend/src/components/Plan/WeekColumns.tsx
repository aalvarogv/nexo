import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskRow } from "@/components/Plan/TaskGroups"
import useCustomToast from "@/hooks/useCustomToast"
import { formatWeekdayShort } from "@/lib/format"
import {
  dayLoadHours,
  dayLoadMinutes,
  formatLoadDuration,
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
  onSelectTask,
}: {
  date: string
  todayIso: string
  tasks: TaskPublic[]
  isDragOver: boolean
  onDragEnter: () => void
  onDragLeave: () => void
  onDrop: (event: React.DragEvent<HTMLDivElement>) => void
  onSelectTask: (id: string) => void
}) {
  const dayTasks = tasksForDate(tasks, date)
  const isToday = date === todayIso
  const isPast = date < todayIso
  const hours = dayLoadHours(tasks, date)
  const minutes = dayLoadMinutes(tasks, date)
  const overloaded = hours > LOAD_WARNING_HOURS
  const day = Number(date.slice(8, 10))
  const weekday = formatWeekdayShort(`${date}T00:00:00`)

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
        "flex min-h-0 min-w-[120px] flex-1 flex-col overflow-hidden rounded-2xl",
        isToday ? "bg-rd-plan-tint" : "bg-rd-surface-subtle",
      )}
    >
      <div
        className={cn(
          "flex shrink-0 flex-col gap-1.5 px-2.5 pt-2.5 pb-2",
          isToday && "bg-rd-plan-tint",
        )}
      >
        <div className="flex items-center justify-between gap-1.5">
          <span
            className={cn(
              "text-[13px] font-semibold",
              isToday ? "text-rd-plan-strong" : "text-rd-ink-2",
            )}
          >
            {weekday}
          </span>
          <span
            className={cn(
              "flex size-6 items-center justify-center rounded-full text-[13px] font-bold",
              isToday ? "bg-rd-plan-accent text-white" : "text-rd-ink",
            )}
          >
            {day}
          </span>
        </div>
        {/* biome-ignore lint/a11y/useSemanticElements: a native <meter> can't
         * host the custom gradient fill div this needs; role="meter" plus
         * the aria-value* attributes below cover the same semantics. */}
        <div
          role="meter"
          aria-label={`Estimated load for ${weekday} ${day}`}
          aria-valuenow={hours}
          aria-valuemin={0}
          aria-valuemax={LOAD_WARNING_HOURS}
          className="h-1.5 overflow-hidden rounded-full bg-rd-divider"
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
        <p className="text-[11px] text-rd-muted">
          {dayTasks.length} {dayTasks.length === 1 ? "task" : "tasks"} ·{" "}
          {formatLoadDuration(minutes)}
        </p>
      </div>
      <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {isDragOver && (
          <div
            aria-hidden="true"
            className="mb-1 flex h-11 items-center justify-center rounded-xl border-2 border-dashed border-rd-plan-accent text-[11px] font-medium text-rd-plan-strong"
          >
            Drop to move here
          </div>
        )}
        {dayTasks.length === 0 ? (
          <p className="px-1 text-[12px] text-rd-muted">Nothing due</p>
        ) : (
          dayTasks.map((task) => (
            <div key={task.id} className="rounded-xl bg-rd-surface px-1">
              <TaskRow
                task={task}
                readOnly={isPast}
                draggable
                wrapTitle
                onSelect={() => onSelectTask(task.id)}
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

/** Plan's week board (docs/design/ui-review-decisions.md fix pass): all 7
 * day columns always visible (shrinking to a ~120px floor rather than
 * hiding), each scrolling inside under its own sticky header, today tinted
 * blue, drag-and-drop between days (NoDateList is the other drop target,
 * for clearing a date). */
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
  const navigate = useNavigate({ from: "/plan" })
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
    <div
      data-testid="plan-week-board"
      className="flex min-h-0 flex-1 gap-2 overflow-x-auto rounded-3xl bg-rd-surface p-2.5"
    >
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
          onSelectTask={(id) =>
            navigate({ search: (prev) => ({ ...prev, task: id }) })
          }
        />
      ))}
    </div>
  )
}
