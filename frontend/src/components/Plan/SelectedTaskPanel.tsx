import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { Mail, X } from "lucide-react"

import type { TaskPublic } from "@/client"
import { TasksService } from "@/client"
import { PriorityControl } from "@/components/Plan/PriorityControl"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { formatFullDate } from "@/lib/format"
import { normalisePriority } from "@/lib/taskPriority"
import { handleError } from "@/utils"

/** Sidebar's Selected task panel (docs/design/ui-guidelines.md's Plan
 * section): priority control and the "From email" link back to Inbox,
 * opened by selecting a task anywhere in Plan (`?task=<id>`). */
export function SelectedTaskPanel({ task }: { task: TaskPublic }) {
  const navigate = useNavigate({ from: "/plan" })
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: (priority: string) =>
      TasksService.updateTask({ path: { id: task.id }, body: { priority } }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  })

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Selected task"
        trailing={
          <button
            type="button"
            aria-label="Close selected task"
            onClick={() =>
              navigate({ search: (prev) => ({ ...prev, task: undefined }) })
            }
            className="flex size-7 items-center justify-center rounded-full bg-rd-surface-subtle"
          >
            <X className="size-3.5" aria-hidden="true" />
          </button>
        }
      />
      <p className="mb-1 text-sm font-semibold text-rd-ink">{task.title}</p>
      <p className="mb-3 text-[13px] text-rd-muted">
        {task.due_date
          ? formatFullDate(`${task.due_date}T00:00:00`)
          : "No date"}
      </p>
      <PriorityControl
        value={normalisePriority(task.priority)}
        onChange={(priority) => mutation.mutate(priority)}
      />
      {task.source_mail_id && (
        <Link
          to="/inbox"
          search={{ mail: task.source_mail_id }}
          className="mt-3 inline-flex w-fit items-center gap-1.5 rounded-full bg-rd-inbox-tint px-3 py-1.5 text-xs font-semibold text-rd-inbox-strong"
        >
          <Mail className="size-3.5" aria-hidden="true" />
          From email — open in Inbox
        </Link>
      )}
    </SurfaceCard>
  )
}
