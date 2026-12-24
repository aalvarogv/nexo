import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Suspense } from "react"

import type { HabitWithProgressPublic } from "@/client"
import { HabitsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

function WeekStrip({ habit }: { habit: HabitWithProgressPublic }) {
  const doneCount = habit.recent_days.filter((day) => day.done).length
  return (
    <div className="flex items-center gap-[3px]">
      <span className="sr-only">
        {doneCount} of the last {habit.recent_days.length} days done
      </span>
      {habit.recent_days.map((day) => (
        <span
          key={day.date}
          aria-hidden="true"
          className={cn(
            "h-5 w-2 rounded",
            // Shape, not just colour, tells done from missed: a filled bar
            // versus an outlined one (§8, colour is never the only signal).
            day.done
              ? "bg-rd-health-accent"
              : "border border-rd-border-strong bg-transparent",
          )}
        />
      ))}
    </div>
  )
}

function HabitRow({ habit }: { habit: HabitWithProgressPublic }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const checkIn = useMutation({
    mutationFn: (done: boolean) =>
      HabitsService.checkInHabit({ path: { id: habit.id }, body: { done } }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["habits"] }),
  })

  return (
    <div className="flex min-h-[48px] items-center gap-3 border-t border-rd-divider">
      {habit.type === "boolean" ? (
        <Checkbox
          checked={habit.today?.done ?? false}
          onCheckedChange={(checked) => checkIn.mutate(checked === true)}
          aria-label={`Check in "${habit.name}"`}
        />
      ) : (
        <span className="w-5 text-center text-xs font-semibold text-rd-muted">
          {habit.today?.value ?? "–"}
        </span>
      )}
      <span className="flex-1 truncate text-sm text-rd-ink">{habit.name}</span>
      <WeekStrip habit={habit} />
    </div>
  )
}

function HabitsCardContent() {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const doneToday = habits.data.filter((habit) => habit.today?.done).length

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Habits"
        trailing={
          <span className="text-[13px] text-rd-muted">
            {doneToday} of {habits.data.length} today
          </span>
        }
      />
      {habits.data.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">No habits yet.</p>
      ) : (
        habits.data.map((habit) => <HabitRow key={habit.id} habit={habit} />)
      )}
    </SurfaceCard>
  )
}

function HabitsCardFallback() {
  return <Skeleton className="h-64 rounded-3xl" />
}

export function HabitsCard() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<HabitsCardFallback />}>
        <HabitsCardContent />
      </Suspense>
    </QueryErrorCard>
  )
}
