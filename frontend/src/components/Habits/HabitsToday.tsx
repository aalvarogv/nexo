import { useSuspenseQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Suspense } from "react"

import { MetricCard, MetricCardSkeleton } from "@/components/Common/MetricCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "./HabitList"

function HabitsTodayContent() {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const doneToday = habits.data.filter((habit) => habit.today?.done).length
  const bestCurrentStreak = habits.data.reduce(
    (max, habit) => Math.max(max, habit.current_streak),
    0,
  )

  return (
    <MetricCard
      domain="habits"
      label="Habits today"
      value={doneToday}
      suffix={` / ${habits.data.length}`}
      context={
        bestCurrentStreak > 0
          ? `🔥 ${bestCurrentStreak} day streak`
          : habits.data.length === 0
            ? "No habits yet"
            : "No streak yet"
      }
    />
  )
}

function HabitsTodayFallback() {
  return <MetricCardSkeleton withIcon={false} />
}

export function HabitsToday() {
  return (
    <div className="flex flex-col gap-2">
      <Link
        to="/habits"
        className="text-sm font-medium text-muted-foreground hover:text-foreground"
      >
        Habits today
      </Link>
      <QueryErrorCard>
        <Suspense fallback={<HabitsTodayFallback />}>
          <HabitsTodayContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
