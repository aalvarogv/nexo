import { useSuspenseQuery } from "@tanstack/react-query"
import { ListTodo } from "lucide-react"
import { Suspense } from "react"

import { HabitsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Skeleton } from "@/components/ui/skeleton"
import AddHabit from "./AddHabit"
import { HabitRow } from "./HabitRow"

/** `days` controls how much `recent_days` history comes back (Today's week
 * strip needs 7; Health's read-only history asks for 28) — the query key
 * includes it so the two don't share a cache entry, but `["habits"]`
 * invalidation (used after every check-in/create/update/delete) still
 * matches both, since TanStack Query's default invalidation is a prefix
 * match. */
export function getHabitsQueryOptions(days = 7) {
  return {
    queryFn: async () =>
      (await HabitsService.readHabits({ query: { days } })).data,
    queryKey: ["habits", days],
  }
}

function HabitListContent() {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())

  return (
    <div className="flex flex-col gap-4">
      {habits.data.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 text-center">
          <div className="mb-4 rounded-full bg-muted p-4">
            <ListTodo className="size-8 text-muted-foreground" />
          </div>
          <h3 className="text-lg font-semibold">
            You don't have any habits yet
          </h3>
          <p className="text-muted-foreground">
            Add a habit to start tracking it
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {habits.data.map((habit) => (
            <HabitRow key={habit.id} habit={habit} />
          ))}
        </div>
      )}
      <AddHabit />
    </div>
  )
}

function HabitListFallback() {
  return (
    <div className="flex flex-col gap-4">
      {Array.from({ length: 3 }).map((_, index) => (
        <div key={index} className="flex items-center gap-3">
          <Skeleton className="size-4" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-4 w-16" />
        </div>
      ))}
    </div>
  )
}

export function HabitList() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<HabitListFallback />}>
        <HabitListContent />
      </Suspense>
    </QueryErrorCard>
  )
}
