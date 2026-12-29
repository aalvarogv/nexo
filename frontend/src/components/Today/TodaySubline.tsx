import { useSuspenseQuery } from "@tanstack/react-query"
import { Suspense } from "react"

import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { useMeteoForecast } from "@/components/Weather/useMeteoForecast"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import { toLocalIsoDate } from "@/lib/planGroups"
import { weatherNote } from "@/lib/weatherNote"

function dueTodayOrEarlier(
  dueDate: string | null | undefined,
  todayIso: string,
) {
  return !!dueDate && dueDate <= todayIso
}

function TodaySublineContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const { data: forecast } = useMeteoForecast()
  const todayIso = toLocalIsoDate(new Date())

  const dueCount = tasks.data.filter(
    (task) => !task.is_completed && dueTodayOrEarlier(task.due_date, todayIso),
  ).length
  const note = forecast ? weatherNote(forecast) : null

  return (
    <p className="text-sm text-rd-muted">
      {dueCount} task{dueCount === 1 ? "" : "s"} due · {habits.data.length}{" "}
      habit
      {habits.data.length === 1 ? "" : "s"}
      {note ? ` · ${note}` : ""}
    </p>
  )
}

function TodaySublineFallback() {
  return <p className="text-sm text-rd-muted">&nbsp;</p>
}

/** The date's subline: "<n> tasks due · <n> habits · <weather note>", no
 * greeting (docs/design/ui-review-decisions.md fix pass, "Today"). */
export function TodaySubline() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<TodaySublineFallback />}>
        <TodaySublineContent />
      </Suspense>
    </QueryErrorCard>
  )
}
