import { Link } from "@tanstack/react-router"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { useResolveExtractedItem } from "@/hooks/useResolveExtractedItem"
import { formatShortDate } from "@/lib/format"
import type { ExtractedItemStatus } from "@/lib/mailCategory"

interface ExtractedItemActionsProps {
  mailId: string
  group: "tasks" | "dates"
  index: number
  status: ExtractedItemStatus
  defaultTitle: string
  defaultDueDate?: string
  itemLabel: string
  taskId?: string | null
  taskDueDate?: string | null
}

// "Add to Plan" opens a short confirm step (pre-filled, editable title and
// date) rather than saving straight away. Once resolved, the item never
// goes back to pending (see docs/agents/pat.md).
export function ExtractedItemActions({
  mailId,
  group,
  index,
  status,
  defaultTitle,
  defaultDueDate,
  itemLabel,
  taskId,
  taskDueDate,
}: ExtractedItemActionsProps) {
  const [confirming, setConfirming] = useState(false)
  const [title, setTitle] = useState(defaultTitle)
  const [dueDate, setDueDate] = useState(defaultDueDate ?? "")
  const resolve = useResolveExtractedItem(mailId)

  if (status === "added") {
    const label = taskDueDate
      ? `Task · ${formatShortDate(`${taskDueDate}T00:00:00`)}`
      : "Task · no date"
    return taskId ? (
      <Link
        to="/plan"
        search={{ task: taskId }}
        className="inline-flex h-8 w-fit items-center rounded-full bg-rd-divider px-3 text-xs font-semibold text-rd-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rd-ink"
      >
        {label}
      </Link>
    ) : (
      <span className="inline-flex h-8 w-fit items-center rounded-full bg-rd-divider px-3 text-xs font-semibold text-rd-ink">
        {label}
      </span>
    )
  }
  if (status === "dismissed") {
    return (
      <span className="inline-flex h-8 w-fit items-center rounded-full bg-rd-divider px-3 text-xs font-medium text-rd-muted">
        Dismissed
      </span>
    )
  }

  if (confirming) {
    return (
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          resolve.mutate(
            {
              group,
              index,
              action: "add_to_plan",
              title,
              dueDate: dueDate || undefined,
            },
            { onSuccess: () => setConfirming(false) },
          )
        }}
      >
        <Input
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          aria-label={`Task title for "${itemLabel}"`}
          className="h-9 min-w-0 flex-1"
          required
        />
        <Input
          type="date"
          value={dueDate}
          onChange={(event) => setDueDate(event.target.value)}
          aria-label={`Due date for "${itemLabel}"`}
          className="h-9 w-[150px]"
        />
        <LoadingButton
          type="submit"
          size="sm"
          loading={resolve.isPending}
          disabled={!title.trim()}
        >
          Confirm
        </LoadingButton>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={resolve.isPending}
          onClick={() => setConfirming(false)}
        >
          Cancel
        </Button>
      </form>
    )
  }

  return (
    <div className="flex gap-2">
      <Button
        type="button"
        size="sm"
        disabled={resolve.isPending}
        onClick={() => setConfirming(true)}
      >
        Add to Plan
      </Button>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={resolve.isPending}
        onClick={() => resolve.mutate({ group, index, action: "dismiss" })}
      >
        Dismiss
      </Button>
    </div>
  )
}
