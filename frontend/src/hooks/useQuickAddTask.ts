import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useMemo, useState } from "react"

import { type TaskCreate, TasksService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { toLocalIsoDate } from "@/lib/planGroups"
import { describeParsedQuickAdd, parseQuickAdd } from "@/lib/quickAddParser"
import type { TaskPriority } from "@/lib/taskPriority"
import { handleError } from "@/utils"

/**
 * Shared behaviour behind Plan's quick-add box and Today's Capture card:
 * parse as you type, create on explicit confirm. See quickAddParser.ts for
 * the supported syntax, documented for users in
 * docs/design/ui-guidelines.md's "Quick add" section. `priority` defaults to
 * "medium" (the backend's own default) — only Plan's quick-add box exposes
 * a control to change it; Today's Capture card never shows it and always
 * creates at the default.
 */
export function useQuickAddTask() {
  const [value, setValue] = useState("")
  const [priority, setPriority] = useState<TaskPriority>("medium")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const today = useMemo(() => new Date(), [])

  const parsed = useMemo(
    () => (value.trim() ? parseQuickAdd(value, today) : undefined),
    [value, today],
  )

  const mutation = useMutation({
    mutationFn: (data: TaskCreate) => TasksService.createTask({ body: data }),
    onSuccess: () => {
      showSuccessToast(
        parsed?.recurrence ? "Recurring task created" : "Task created",
      )
      setValue("")
      setPriority("medium")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
  })

  const submit = () => {
    if (!parsed?.title) {
      showErrorToast("Add a title")
      return
    }
    mutation.mutate({
      title: parsed.title,
      due_date: parsed.dueDate,
      due_time: parsed.dueTime,
      duration_minutes: parsed.durationMinutes,
      priority,
      recurrence: parsed.recurrence
        ? {
            frequency: parsed.recurrence.frequency,
            weekdays: parsed.recurrence.weekdays?.join(","),
            end_date: parsed.recurrence.endDate,
            end_count: parsed.recurrence.endCount,
          }
        : undefined,
    })
  }

  const preview = parsed
    ? describeParsedQuickAdd(parsed, toLocalIsoDate(today))
    : ""

  return {
    value,
    setValue,
    priority,
    setPriority,
    parsed,
    preview,
    submit,
    isPending: mutation.isPending,
  }
}
