import { useSuspenseQuery } from "@tanstack/react-query"
import { ListTodo } from "lucide-react"
import { type ComponentProps, Suspense } from "react"

import type { HabitWithProgressPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import AddHabit from "@/components/Habits/AddHabit"
import { HabitActionsMenu } from "@/components/Habits/HabitActionsMenu"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"

const HISTORY_DAYS = 28

function completionPercent(habit: HabitWithProgressPublic): number {
  const done = habit.recent_days.filter((day) => day.done).length
  return Math.round((done / habit.recent_days.length) * 100)
}

/** One habit's 28-day read-only history row: completion %, streaks, and the
 * habit-management actions (add/edit/delete) — never a tick-in control.
 * Ticking stays on Today, the habit's one check-in point
 * (docs/design/ui-review-decisions.md "Today"). */
function HabitHistoryRow({ habit }: { habit: HabitWithProgressPublic }) {
  return (
    <div
      data-testid="habit-row"
      className="flex min-h-12 items-center gap-3 border-t border-rd-divider py-2"
    >
      <span className="flex-1 truncate text-sm text-rd-ink">{habit.name}</span>
      <span className="text-sm font-semibold text-rd-ink">
        {completionPercent(habit)}%
      </span>
      <span className="whitespace-nowrap text-xs text-rd-muted">
        {habit.current_streak > 0
          ? `${habit.current_streak}d streak`
          : "No current streak"}
        {habit.best_streak > 0 && ` · best ${habit.best_streak}d`}
      </span>
      <HabitActionsMenu habit={habit} />
    </div>
  )
}

function HabitHistoryContent() {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions(HISTORY_DAYS))

  return (
    <div className="flex flex-col gap-1">
      {habits.data.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-10 text-center">
          <div className="mb-3 rounded-full bg-rd-divider p-4">
            <ListTodo className="size-7 text-rd-muted" aria-hidden="true" />
          </div>
          <p className="text-sm font-semibold text-rd-ink">
            You don't have any habits yet
          </p>
          <p className="text-sm text-rd-muted">
            Add one to start tracking its 28-day history
          </p>
        </div>
      ) : (
        habits.data.map((habit) => (
          <HabitHistoryRow key={habit.id} habit={habit} />
        ))
      )}
      <div className="mt-2">
        <AddHabit />
      </div>
    </div>
  )
}

function HabitHistoryFallback() {
  return (
    <div className="flex flex-col gap-3">
      {Array.from({ length: 3 }, (_, i) => (
        <Skeleton key={i} className="h-12 w-full" />
      ))}
    </div>
  )
}

/** Health's read-only 28-day habit history (completion %, current/best
 * streak) plus habit management — the one tick-in point stays Today's
 * `HabitsCard`. Forwards any other div prop (e.g. `data-testid`) straight
 * onto the root element, as `SurfaceCard` already does. */
export function HabitHistoryCard({
  className,
  ...rest
}: ComponentProps<"div">) {
  return (
    <SurfaceCard className={className} {...rest}>
      <SurfaceCardHeader title="Habits · last 28 days" />
      <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto">
        <QueryErrorCard>
          <Suspense fallback={<HabitHistoryFallback />}>
            <HabitHistoryContent />
          </Suspense>
        </QueryErrorCard>
      </div>
    </SurfaceCard>
  )
}
