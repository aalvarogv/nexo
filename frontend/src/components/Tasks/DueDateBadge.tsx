import { Badge } from "@/components/ui/badge"
import { formatDateWithYear } from "@/lib/format"
import { toLocalIsoDate } from "@/lib/planGroups"

function formatDate(dueDate: string) {
  return formatDateWithYear(new Date(`${dueDate}T00:00:00`))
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

  const todayIso = toLocalIsoDate(new Date())

  if (!isCompleted && dueDate < todayIso) {
    return <Badge variant="destructive">Overdue</Badge>
  }
  if (dueDate === todayIso) {
    return <Badge variant="secondary">Today</Badge>
  }
  return <Badge variant="outline">{formatDate(dueDate)}</Badge>
}
