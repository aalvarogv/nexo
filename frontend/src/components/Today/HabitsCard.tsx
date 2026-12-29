import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Suspense, useState } from "react"

import type { HabitWithProgressPublic } from "@/client"
import { HabitsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { ScrollCard } from "@/components/Layout/OneScreenPage"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCardHeader } from "@/components/ui/surface-card"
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
  const [value, setValue] = useState(habit.today?.value?.toString() ?? "")
  const checkIn = useMutation({
    mutationFn: (body: { done?: boolean; value?: number }) =>
      HabitsService.checkInHabit({ path: { id: habit.id }, body }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["habits"] }),
  })

  const commitValue = () => {
    const parsed = Number(value)
    if (value === "" || Number.isNaN(parsed) || parsed === habit.today?.value) {
      return
    }
    checkIn.mutate({ value: parsed })
  }

  return (
    <div
      data-testid="habit-row"
      className="flex min-h-[48px] items-center gap-3 border-t border-rd-divider"
    >
      {habit.type === "boolean" ? (
        <Checkbox
          checked={habit.today?.done ?? false}
          onCheckedChange={(checked) =>
            checkIn.mutate({ done: checked === true })
          }
          aria-label={`Check in "${habit.name}"`}
        />
      ) : (
        <Input
          type="number"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onBlur={commitValue}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault()
              commitValue()
            }
          }}
          placeholder="0"
          className="h-8 w-14 px-1.5 text-center"
          aria-label={`Log ${habit.unit ?? ""} for "${habit.name}"`}
        />
      )}
      <span className="flex-1 truncate text-sm text-rd-ink">{habit.name}</span>
      <span className="shrink-0 text-[13px] text-rd-muted">
        {habit.current_streak}d streak
      </span>
      <WeekStrip habit={habit} />
    </div>
  )
}

function HabitsCardContent() {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const doneToday = habits.data.filter((habit) => habit.today?.done).length

  return (
    <ScrollCard
      className="h-full"
      header={
        <SurfaceCardHeader
          title="Habits"
          trailing={
            <span className="text-[13px] text-rd-muted">
              {doneToday} of {habits.data.length} today
            </span>
          }
        />
      }
    >
      {habits.data.length === 0 ? (
        <p className="py-4 text-sm text-rd-muted">No habits yet.</p>
      ) : (
        habits.data.map((habit) => <HabitRow key={habit.id} habit={habit} />)
      )}
    </ScrollCard>
  )
}

function HabitsCardFallback() {
  return <Skeleton className="h-full rounded-3xl" />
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
