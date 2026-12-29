import { createFileRoute } from "@tanstack/react-router"

import { OneScreenPage } from "@/components/Layout/OneScreenPage"
import { HabitsCard } from "@/components/Today/HabitsCard"
import { NeedsYouCard } from "@/components/Today/NeedsYouCard"
import { PlanCard } from "@/components/Today/PlanCard"
import { TodayHero } from "@/components/Today/TodayHero"
import { TodaySubline } from "@/components/Today/TodaySubline"
import { TodayWeatherCard } from "@/components/Today/TodayWeatherCard"
import { formatFullDate } from "@/lib/format"

// Mourinho's check-in card and the separate Capture card used to live
// here; the UI review moves the check-in to Work (its own agent's home
// section, guidelines §2) and folds capture into Today's plan card
// (docs/design/ui-review-decisions.md fix pass, "Today").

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
  const today = formatFullDate(new Date())

  return (
    <OneScreenPage
      title={today}
      subline={<TodaySubline />}
      gridClassName="desk:grid-cols-12 desk:grid-rows-[minmax(0,200px)_minmax(0,1fr)_auto]"
    >
      <div
        data-testid="today-region-hero"
        className="desk:col-span-8 desk:h-full desk:min-h-0"
      >
        <TodayHero />
      </div>
      <div
        data-testid="today-region-weather"
        className="desk:col-span-4 desk:h-full desk:min-h-0"
      >
        <TodayWeatherCard />
      </div>
      <div
        data-testid="today-region-plan"
        className="desk:col-span-8 desk:h-full desk:min-h-0"
      >
        <PlanCard />
      </div>
      <div
        data-testid="today-region-habits"
        className="desk:col-span-4 desk:h-full desk:min-h-0"
      >
        <HabitsCard />
      </div>
      <div data-testid="today-region-needs-you" className="desk:col-span-12">
        <NeedsYouCard />
      </div>
    </OneScreenPage>
  )
}
