import { createFileRoute } from "@tanstack/react-router"

import { CaptureCard } from "@/components/Today/CaptureCard"
import { HabitsCard } from "@/components/Today/HabitsCard"
import { NeedsYouCard } from "@/components/Today/NeedsYouCard"
import { PlanCard } from "@/components/Today/PlanCard"
import { TodayHero } from "@/components/Today/TodayHero"
import { TodayWeatherCard } from "@/components/Today/TodayWeatherCard"
import useAuth from "@/hooks/useAuth"
import { formatFullDate } from "@/lib/format"
import { getGreeting } from "@/utils"

// Mourinho's check-in card used to live here; the UI review moves it to
// Work (its own agent's home section, guidelines §2) — see PR for the Work
// section. `CheckinCard` itself is untouched, just unused until that PR.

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
  const today = formatFullDate(now)

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          {greeting}, {currentUser?.full_name || currentUser?.email}
        </h1>
        <p className="text-muted-foreground">{today}</p>
      </div>
      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-12 md:gap-[18px]">
        <div className="order-1 md:col-span-7">
          <TodayHero />
        </div>
        <div className="order-2 md:col-span-5">
          <NeedsYouCard />
        </div>
        <div className="order-3 md:col-span-3">
          <TodayWeatherCard />
        </div>
        <div className="order-4 md:order-5 md:col-span-7">
          <PlanCard />
        </div>
        <div className="order-5 md:order-4 md:col-span-4">
          <HabitsCard />
        </div>
        <div className="order-6 md:col-span-5">
          <CaptureCard />
        </div>
      </div>
    </div>
  )
}
