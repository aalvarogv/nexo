import { createFileRoute } from "@tanstack/react-router"

import { CheckinCard } from "@/components/Mourinho/CheckinCard"
import { CaptureCard } from "@/components/Today/CaptureCard"
import { DecisionsCard } from "@/components/Today/DecisionsCard"
import { HabitsCard } from "@/components/Today/HabitsCard"
import { OvernightCard } from "@/components/Today/OvernightCard"
import { PlanCard } from "@/components/Today/PlanCard"
import { TodayHero } from "@/components/Today/TodayHero"
import { TodayWeatherCard } from "@/components/Today/TodayWeatherCard"
import useAuth from "@/hooks/useAuth"
import { formatFullDate } from "@/lib/format"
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
        <div className="order-2 md:order-3 md:col-span-5">
          <DecisionsCard />
        </div>
        <div className="order-3 md:order-2 md:col-span-5">
          <OvernightCard />
        </div>
        <div className="order-4 md:col-span-3">
          <TodayWeatherCard />
        </div>
        <div className="order-5 md:order-6 md:col-span-7">
          <PlanCard />
        </div>
        <div className="order-6 md:order-5 md:col-span-4">
          <HabitsCard />
        </div>
        <div className="order-7 md:col-span-5">
          <CaptureCard />
        </div>
      </div>
      {/* Superuser-only API: the check-in is the owner's. */}
      {currentUser?.is_superuser && <CheckinCard />}
    </div>
  )
}
