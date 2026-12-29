import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Mail } from "lucide-react"
import { useState } from "react"

import { type TaskPublic, TasksService } from "@/client"
import { TaskActionsMenu } from "@/components/Tasks/TaskActionsMenu"
import { Checkbox } from "@/components/ui/checkbox"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { TintCard } from "@/components/ui/tint-card"
import useCustomToast from "@/hooks/useCustomToast"
import type { TaskGroup } from "@/lib/planGroups"
import {
  isLifeArea,
  lifeAreaChipClasses,
  lifeAreaIcon,
  lifeAreaLabel,
} from "@/lib/taskLifeArea"
import {
  normalisePriority,
  priorityBorderClass,
  priorityChipClasses,
  priorityIcon,
  priorityLabel,
} from "@/lib/taskPriority"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

export function TaskRow({
  task,
  readOnly = false,
  draggable = false,
  onDragStart,
  wrapTitle = false,
  onSelect,
}: {
  task: TaskPublic
  /** Hides edit/delete — the day it's shown for is in the past (§6 "Day summary"). */
  readOnly?: boolean
  /** Week view only — lets a day column or the sidebar's No-date list
   * receive it as a native HTML5 drag-and-drop source (ADR-less judgment
   * call: no drag-and-drop library is a project dependency, and the native
   * API covers "drop a card onto a day/No-date" without adding one; a task
   * stays fully movable without dragging too, via its own edit dialog, for
   * anyone who can't or doesn't want to drag). */
  draggable?: boolean
  onDragStart?: (event: React.DragEvent<HTMLDivElement>) => void
  /** The week board's own cards: a title must never be truncated there
   * (docs/design/ui-review-decisions.md fix pass, "Plan"), so it wraps
   * onto as many lines as it needs instead of the usual single-line
   * ellipsis. */
  wrapTitle?: boolean
  /** Opens the floating Selected task panel for this task (fix pass,
   * "Plan"). Only the title is the click/keyboard target — the row also
   * hosts the checkbox, the actions menu and (sometimes) the email link,
   * which all need their own separate hit targets. */
  onSelect?: () => void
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

  const priority = normalisePriority(task.priority)
  const PriorityIcon = priorityIcon(priority)
  const area = isLifeArea(task.life_area) ? task.life_area : null
  const AreaIcon = area ? lifeAreaIcon(area) : null

  const titleClassName = cn(
    "min-w-0 flex-1 text-sm",
    wrapTitle ? "break-words" : "truncate",
    task.is_completed ? "text-rd-done line-through" : "text-rd-ink",
  )
  const title = onSelect ? (
    <button
      type="button"
      onClick={onSelect}
      className={cn(titleClassName, "text-left")}
    >
      {task.title}
    </button>
  ) : (
    <span className={titleClassName}>{task.title}</span>
  )

  const chips = (
    <>
      <span
        className={cn(
          "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold",
          priorityChipClasses(priority),
        )}
      >
        <PriorityIcon className="size-3" aria-hidden="true" />
        {priorityLabel(priority)}
      </span>
      {area && AreaIcon && (
        <span
          className={cn(
            "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold",
            lifeAreaChipClasses(area),
          )}
        >
          <AreaIcon className="size-3" aria-hidden="true" />
          {lifeAreaLabel(area)}
        </span>
      )}
      {task.source_mail_id && (
        <Link
          to="/inbox"
          search={{ mail: task.source_mail_id }}
          aria-label="From email — open in Inbox"
          className="inline-flex shrink-0 items-center gap-1 rounded-full bg-rd-inbox-tint px-2 py-0.5 text-[11px] font-semibold text-rd-inbox-strong"
        >
          <Mail className="size-3" aria-hidden="true" />
          From email
        </Link>
      )}
      {task.due_time ? (
        <span className="shrink-0 text-[13px] font-medium text-rd-muted">
          {task.due_time.slice(0, 5)}
        </span>
      ) : null}
      {readOnly ? null : <TaskActionsMenu task={task} />}
    </>
  )

  if (wrapTitle) {
    // The week board's columns can be as narrow as ~120px (docs/design/
    // ui-review-decisions.md fix pass, "Plan") — too narrow to fit the
    // checkbox, title and every chip on one line without crushing the
    // title to zero width, so the chips get their own wrapping row below
    // the checkbox + title instead of fighting them for space on one.
    return (
      // Native HTML5 drag source, not a click/keyboard target — the task
      // stays fully usable without dragging via its checkbox and actions menu.
      // biome-ignore lint/a11y/noStaticElementInteractions: see comment above
      <div
        data-testid="task-row"
        draggable={draggable}
        onDragStart={onDragStart}
        className={cn(
          "flex flex-col gap-1.5 border-t border-rd-divider border-l-4 py-2 pl-2",
          priorityBorderClass(priority),
          draggable && "cursor-grab active:cursor-grabbing",
        )}
      >
        <div className="flex items-start gap-2">
          <Checkbox
            checked={task.is_completed}
            onCheckedChange={(checked) => mutation.mutate(checked === true)}
            aria-label={`Mark "${task.title}" as completed`}
            className="mt-0.5"
          />
          {title}
        </div>
        <div className="flex flex-wrap items-center gap-1 pl-7">{chips}</div>
      </div>
    )
  }

  return (
    // Native HTML5 drag source, not a click/keyboard target — the task
    // stays fully usable without dragging via its checkbox and actions menu.
    // biome-ignore lint/a11y/noStaticElementInteractions: see comment above
    <div
      data-testid="task-row"
      draggable={draggable}
      onDragStart={onDragStart}
      className={cn(
        "flex min-h-[50px] items-center gap-3 border-t border-rd-divider border-l-4 pl-2",
        priorityBorderClass(priority),
        draggable && "cursor-grab active:cursor-grabbing",
      )}
    >
      <Checkbox
        checked={task.is_completed}
        onCheckedChange={(checked) => mutation.mutate(checked === true)}
        aria-label={`Mark "${task.title}" as completed`}
      />
      {title}
      {chips}
    </div>
  )
}

export function TaskGroupSection({
  group,
  onSelectTask,
}: {
  group: TaskGroup
  onSelectTask?: (id: string) => void
}) {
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
          <TaskRow
            key={task.id}
            task={task}
            onSelect={onSelectTask ? () => onSelectTask(task.id) : undefined}
          />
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
        // ADR 0021 "one light tint card per section" — the collapsed
        // completed-tasks archive is Plan's.
        <TintCard section="plan">
          {tasks.map((task) => (
            <TaskRow key={task.id} task={task} />
          ))}
        </TintCard>
      ) : null}
    </div>
  )
}
