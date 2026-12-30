import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import { HealthService } from "@/client"
import { HabitHistoryCard } from "@/components/Health/HabitHistoryCard"
import {
  HealthRangeSwitcher,
  HealthTrends,
  type RangeDays,
} from "@/components/Health/HealthTrends"
import { MovementCard } from "@/components/Health/MovementCard"
import { SleepCard } from "@/components/Health/SleepCard"
import { OneScreenPage } from "@/components/Layout/OneScreenPage"

// 90 days covers the widest trend range selector (HealthRangeSwitcher's
// 7/28/90).
const SAMPLE_DAYS = 90

function samplesQueryOptions() {
  return {
    queryKey: ["health", "samples", SAMPLE_DAYS],
    queryFn: async () =>
      (await HealthService.readSamples({ query: { days: SAMPLE_DAYS } })).data,
  }
}

function Health() {
  const { data, isPending, isError, refetch } = useQuery(samplesQueryOptions())
  const samples = data?.data
  const [range, setRange] = useState<RangeDays>(28)

  return (
    <OneScreenPage
      title="Health"
      subline="Sleep, movement, trends and habits — synced by Baymax"
      controls={<HealthRangeSwitcher range={range} onChange={setRange} />}
      gridClassName="desk:grid-rows-[auto_minmax(0,1fr)]"
    >
      <div className="flex shrink-0 flex-col gap-3.5">
        {isError && (
          <div className="flex min-h-11 items-center gap-3 text-sm text-rd-muted">
            <span>Couldn't load your health data.</span>
            <button
              type="button"
              onClick={() => refetch()}
              className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
            >
              Retry
            </button>
          </div>
        )}
        <div
          className="grid grid-cols-1 gap-3.5 desk:grid-cols-5"
          data-testid="summary-row"
        >
          <SleepCard samples={samples} isPending={isPending} />
          <MovementCard samples={samples} isPending={isPending} />
          <HealthTrends samples={samples} isPending={isPending} days={range} />
        </div>
      </div>
      <HabitHistoryCard
        className="min-h-0 flex-1 overflow-hidden"
        data-testid="habit-history"
      />
    </OneScreenPage>
  )
}

export const Route = createFileRoute("/_layout/health")({
  component: Health,
  head: () => ({ meta: [{ title: "Health - Nexo" }] }),
})
