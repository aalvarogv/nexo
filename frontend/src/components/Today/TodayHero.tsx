import { useSuspenseQuery } from "@tanstack/react-query"
import { Suspense } from "react"

import type { TaskPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { HeroCard } from "@/components/ui/hero-card"
import { Skeleton } from "@/components/ui/skeleton"
import { getTasksQueryOptions } from "@/hooks/useTasks"
import { formatTime } from "@/lib/format"
import { toLocalIsoDate } from "@/lib/planGroups"

function dueTodayOrEarlier(task: TaskPublic, todayIso: string): boolean {
  return !!task.due_date && task.due_date <= todayIso
}

function TodayHeroContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const todayIso = toLocalIsoDate(new Date())

  const dueTasks = tasks.data.filter((task) =>
    dueTodayOrEarlier(task, todayIso),
  )
  const doneTasks = dueTasks.filter((task) => task.is_completed)
  const doneHabits = habits.data.filter((habit) => habit.today?.done)

  const total = dueTasks.length + habits.data.length
  const done = doneTasks.length + doneHabits.length
  const percent = total === 0 ? null : Math.round((done / total) * 100)

  const nextTask = dueTasks
    .filter((task) => !task.is_completed)
    .sort((a, b) => (a.due_date ?? "").localeCompare(b.due_date ?? ""))[0]

  return (
    <HeroCard
      section="today"
      kicker="Your day"
      meta={`Updated ${formatTime(new Date())}`}
    >
      {percent === null ? (
        <p className="shrink-0 text-base text-white/90">
          Nothing due today, and no habits set up yet.
        </p>
      ) : (
        <div className="flex shrink-0 flex-col gap-2">
          <div className="flex items-baseline gap-2.5">
            <span className="text-5xl font-bold tracking-tight">
              {percent}%
            </span>
            <span className="text-base text-white/85">of today done</span>
          </div>
          <div className="h-2 rounded-full bg-white/22">
            <div
              className="h-2 rounded-full bg-white"
              style={{ width: `${percent}%` }}
            />
          </div>
        </div>
      )}
      <p className="mt-auto shrink-0 truncate text-sm text-white/85">
        {doneTasks.length} of {dueTasks.length} tasks · {doneHabits.length} of{" "}
        {habits.data.length} habits
        {nextTask ? ` · next: ${nextTask.title}` : ""}
      </p>
    </HeroCard>
  )
}

function TodayHeroFallback() {
  return <Skeleton className="min-h-[190px] rounded-3xl" />
}

export function TodayHero() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<TodayHeroFallback />}>
        <TodayHeroContent />
      </Suspense>
    </QueryErrorCard>
  )
}
