import { createFileRoute } from "@tanstack/react-router"

import { HabitsToday } from "@/components/Habits/HabitsToday"
import { CheckinCard } from "@/components/Mourinho/CheckinCard"
import { TodayTasks } from "@/components/Tasks/TodayTasks"
import { WeatherCard } from "@/components/Weather/WeatherCard"
import useAuth from "@/hooks/useAuth"
import { getGreeting } from "@/utils"

export const Route = createFileRoute("/_layout/")({
  component: Today,
  head: () => ({
    meta: [
      {
        title: "Today - Nexo",
      },
    ],
  }),
})

function Today() {
  const { user: currentUser } = useAuth()
  const now = new Date()
  const greeting = getGreeting(now)
  const today = now.toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
  })

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          {greeting}, {currentUser?.full_name || currentUser?.email} 👋
        </h1>
        <p className="text-muted-foreground">{today}</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <WeatherCard />
        <TodayTasks />
        <HabitsToday />
        {/* Superuser-only API: the check-in is the owner's. */}
        {currentUser?.is_superuser && <CheckinCard />}
      </div>
    </div>
  )
}
