import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { CalendarClock } from "lucide-react"
import { Suspense } from "react"

import type { HabitWithProgressPublic, TaskPublic } from "@/client"
import { HabitsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { getHabitsQueryOptions } from "@/components/Habits/HabitList"
import { TaskRow } from "@/components/Plan/TaskGroups"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { formatFullDate } from "@/lib/format"
import { tasksForDate } from "@/lib/planGroups"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

function HabitStatusRow({
  habit,
  selectedIso,
  isToday,
}: {
  habit: HabitWithProgressPublic
  selectedIso: string
  isToday: boolean
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const checkIn = useMutation({
    mutationFn: (done: boolean) =>
      HabitsService.checkInHabit({ path: { id: habit.id }, body: { done } }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["habits"] }),
  })

  const day = habit.recent_days.find((d) => d.date === selectedIso)
  if (!day) return null

  return (
    <div className="flex min-h-[44px] items-center gap-3 border-t border-rd-divider">
      {isToday ? (
        <Checkbox
          checked={day.done}
          onCheckedChange={(checked) => checkIn.mutate(checked === true)}
          aria-label={`Check in "${habit.name}"`}
        />
      ) : (
        <span
          aria-hidden="true"
          className={cn(
            "size-4 rounded",
            day.done
              ? "bg-rd-health-accent"
              : "border border-rd-border-strong bg-transparent",
          )}
        />
      )}
      <span className="flex-1 truncate text-sm text-rd-ink">{habit.name}</span>
      <span className="text-[13px] text-rd-muted">
        {day.done ? "Done" : "Missed"}
      </span>
    </div>
  )
}

function HabitsSection({
  selectedIso,
  isToday,
}: {
  selectedIso: string
  isToday: boolean
}) {
  const { data: habits } = useSuspenseQuery(getHabitsQueryOptions())
  const tracked = habits.data.filter((h) =>
    h.recent_days.some((d) => d.date === selectedIso),
  )

  return (
    <SurfaceCard>
      <SurfaceCardHeader title="Habits" />
      {habits.data.length === 0 ? (
        <p className="py-3 text-sm text-rd-muted">No habits yet.</p>
      ) : tracked.length === 0 ? (
        <p className="py-3 text-sm text-rd-muted">
          No habit data for this day.
        </p>
      ) : (
        tracked.map((habit) => (
          <HabitStatusRow
            key={habit.id}
            habit={habit}
            selectedIso={selectedIso}
            isToday={isToday}
          />
        ))
      )}
    </SurfaceCard>
  )
}

function HabitsSectionFallback() {
  return <Skeleton className="h-28 rounded-3xl" />
}

function TasksSection({
  tasks,
  isPast,
}: {
  tasks: TaskPublic[]
  isPast: boolean
}) {
  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title="Tasks"
        trailing={
          tasks.length > 0 ? (
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {tasks.filter((t) => t.is_completed).length} / {tasks.length}
            </span>
          ) : undefined
        }
      />
      {tasks.length === 0 ? (
        <p className="py-3 text-sm text-rd-muted">No tasks due this day.</p>
      ) : (
        tasks.map((task) => (
          <TaskRow key={task.id} task={task} readOnly={isPast} />
        ))
      )}
    </SurfaceCard>
  )
}

function EventsSection() {
  return (
    <SurfaceCard>
      <SurfaceCardHeader title="Events" />
      <div className="flex items-center gap-3 rounded-[18px] bg-rd-surface-subtle p-4">
        <CalendarClock className="size-5 shrink-0 text-rd-muted" />
        <p className="text-sm text-rd-muted">
          Calendar events will show up here once Casio connects your calendar.
        </p>
      </div>
    </SurfaceCard>
  )
}

export function DaySummary({
  selectedIso,
  todayIso,
  tasks,
}: {
  selectedIso: string
  todayIso: string
  tasks: TaskPublic[]
}) {
  const isToday = selectedIso === todayIso
  const isPast = selectedIso < todayIso
  const dayTasks = tasksForDate(tasks, selectedIso)

  return (
    <section data-testid="day-summary" aria-label="Day summary">
      <div className="mb-2 flex items-center gap-2">
        <h2 className="text-lg font-bold tracking-tight text-rd-ink">
          {formatFullDate(`${selectedIso}T00:00:00`)}
        </h2>
        {isToday && (
          <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
            Today
          </span>
        )}
        {isPast && (
          <span className="text-xs text-rd-muted">
            Read-only — tick tasks only
          </span>
        )}
      </div>
      <div className="flex flex-col gap-3">
        <TasksSection tasks={dayTasks} isPast={isPast} />
        <QueryErrorCard>
          <Suspense fallback={<HabitsSectionFallback />}>
            <HabitsSection selectedIso={selectedIso} isToday={isToday} />
          </Suspense>
        </QueryErrorCard>
        <EventsSection />
      </div>
    </section>
  )
}
