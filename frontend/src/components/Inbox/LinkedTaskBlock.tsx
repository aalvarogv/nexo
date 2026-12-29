import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import type { MailMessagePublic } from "@/client"
import { TasksService } from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { formatShortDate } from "@/lib/format"
import { handleError } from "@/utils"

function taskChipLabel(dueDate: string | null): string {
  return dueDate
    ? `Task · ${formatShortDate(`${dueDate}T00:00:00`)}`
    : "Task · no date"
}

/** The mail's own Plan link (Task.source_mail_id), for a message with no
 * extracted dates/tasks to show a "Task ·"/"+ Add to Plan" chip under
 * (MailPreview only renders this when "Found in this email" has nothing
 * — that section's own ExtractedItemActions already covers the same
 * ground, per item, once there's something extracted). */
export function LinkedTaskBlock({ message }: { message: MailMessagePublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const { data } = useQuery({
    queryKey: ["tasks", "source-mail", message.id],
    queryFn: async () =>
      (
        await TasksService.readTasks({
          query: { source_mail_id: message.id, limit: 10 },
        })
      ).data,
  })
  const addToPlan = useMutation({
    mutationFn: () =>
      TasksService.createTask({
        body: {
          title: message.subject || message.summary,
          source_mail_id: message.id,
        },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const tasks = data?.data ?? []
  if (data === undefined) return null

  return (
    <div className="flex flex-wrap items-center gap-2">
      {tasks.map((task) => (
        <Link
          key={task.id}
          to="/plan"
          search={{ task: task.id }}
          className="inline-flex h-8 w-fit items-center rounded-full bg-rd-divider px-3 text-xs font-semibold text-rd-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rd-ink"
        >
          {taskChipLabel(task.due_date ?? null)}
        </Link>
      ))}
      {tasks.length === 0 && (
        <LoadingButton
          size="sm"
          variant="outline"
          loading={addToPlan.isPending}
          onClick={() => addToPlan.mutate()}
        >
          + Add to Plan
        </LoadingButton>
      )}
    </div>
  )
}
