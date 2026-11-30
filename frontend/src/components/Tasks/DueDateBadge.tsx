import { Badge } from "@/components/ui/badge"

function formatDate(dueDate: string) {
  return new Date(`${dueDate}T00:00:00`).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  })
}

export function DueDateBadge({
  dueDate,
  isCompleted,
}: {
  dueDate: string | null | undefined
  isCompleted: boolean | null | undefined
}) {
  if (!dueDate) {
    return <Badge variant="outline">No due date</Badge>
  }

  const todayIso = new Date().toISOString().slice(0, 10)

  if (!isCompleted && dueDate < todayIso) {
    return <Badge variant="destructive">Overdue</Badge>
  }
  if (dueDate === todayIso) {
    return <Badge variant="secondary">Today</Badge>
  }
  return <Badge variant="outline">{formatDate(dueDate)}</Badge>
}
