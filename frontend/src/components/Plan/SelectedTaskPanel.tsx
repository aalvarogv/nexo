import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { Mail, X } from "lucide-react"
import { useEffect, useRef } from "react"

import type { TaskPublic } from "@/client"
import { TasksService } from "@/client"
import { PriorityControl } from "@/components/Plan/PriorityControl"
import useCustomToast from "@/hooks/useCustomToast"
import { sectionGradient } from "@/lib/sections"
import { LIFE_AREAS, lifeAreaLabel } from "@/lib/taskLifeArea"
import { normalisePriority } from "@/lib/taskPriority"
import { handleError } from "@/utils"

/** Floats over the sidebar when a task card is selected anywhere in Plan
 * (`?task=<id>`), docs/design/ui-review-decisions.md fix pass: a blue
 * gradient panel with editable priority, date, time, duration and section,
 * and the "From email" link back to Inbox. Esc or the close button closes
 * returns focus to whatever opened it. */
export function SelectedTaskPanel({ task }: { task: TaskPublic }) {
  const navigate = useNavigate({ from: "/plan" })
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const previouslyFocused = useRef<HTMLElement | null>(null)

  const close = () =>
    navigate({ search: (prev) => ({ ...prev, task: undefined }) })

  useEffect(() => {
    previouslyFocused.current = document.activeElement as HTMLElement | null
    closeButtonRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") close()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => {
      window.removeEventListener("keydown", onKeyDown)
      previouslyFocused.current?.focus()
    }
    // biome-ignore lint/correctness/useExhaustiveDependencies: mount/unmount only — close is recreated every render
  }, [close])

  const mutation = useMutation({
    mutationFn: (body: {
      priority?: string
      due_date?: string | null
      due_time?: string | null
      duration_minutes?: number
      life_area?: string | null
    }) => TasksService.updateTask({ path: { id: task.id }, body }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  })

  return (
    <div
      data-testid="selected-task-panel"
      role="dialog"
      aria-label="Selected task"
      className="absolute inset-0 z-20 flex flex-col gap-3 overflow-y-auto rounded-3xl p-4 text-white"
      style={{ backgroundImage: sectionGradient("plan") }}
    >
      <div className="flex shrink-0 items-start justify-between gap-3">
        <p className="min-w-0 flex-1 text-base font-bold break-words">
          {task.title}
        </p>
        <button
          ref={closeButtonRef}
          type="button"
          aria-label="Close selected task"
          onClick={close}
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-white/15"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <label className="flex flex-col gap-1 text-[12px] font-medium text-white/80">
          Date
          <input
            type="date"
            defaultValue={task.due_date ?? ""}
            onBlur={(event) =>
              mutation.mutate({ due_date: event.target.value || null })
            }
            className="h-10 rounded-xl border border-white/20 bg-white/10 px-3 text-sm text-white [color-scheme:dark]"
          />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-white/80">
          Time
          <input
            type="time"
            defaultValue={task.due_time?.slice(0, 5) ?? ""}
            disabled={!task.due_date}
            onBlur={(event) =>
              mutation.mutate({ due_time: event.target.value || null })
            }
            className="h-10 rounded-xl border border-white/20 bg-white/10 px-3 text-sm text-white [color-scheme:dark] disabled:opacity-50"
          />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-white/80">
          Duration (min)
          <input
            type="number"
            min={5}
            max={24 * 60}
            defaultValue={task.duration_minutes}
            onBlur={(event) => {
              const value = Number(event.target.value)
              if (Number.isInteger(value) && value >= 5 && value <= 24 * 60) {
                mutation.mutate({ duration_minutes: value })
              }
            }}
            className="h-10 rounded-xl border border-white/20 bg-white/10 px-3 text-sm text-white"
          />
        </label>
        <label className="flex flex-col gap-1 text-[12px] font-medium text-white/80">
          Section
          <select
            defaultValue={task.life_area ?? ""}
            onChange={(event) =>
              mutation.mutate({ life_area: event.target.value || null })
            }
            className="h-10 rounded-xl border border-white/20 bg-white/10 px-3 text-sm text-white"
          >
            <option className="text-rd-ink" value="">
              None
            </option>
            {LIFE_AREAS.map((area) => (
              <option className="text-rd-ink" key={area} value={area}>
                {lifeAreaLabel(area)}
              </option>
            ))}
          </select>
        </label>
      </div>

      <PriorityControl
        value={normalisePriority(task.priority)}
        onChange={(priority) => mutation.mutate({ priority })}
      />

      {task.source_mail_id && (
        <div className="mt-1 flex flex-col gap-1.5 rounded-2xl bg-white/10 p-3">
          <p className="text-[12px] font-semibold text-white/80">From email</p>
          <Link
            to="/inbox"
            search={{ mail: task.source_mail_id }}
            className="inline-flex w-fit items-center gap-1.5 text-sm font-semibold text-white"
          >
            <Mail className="size-3.5" aria-hidden="true" />
            Open in Inbox →
          </Link>
        </div>
      )}
    </div>
  )
}
