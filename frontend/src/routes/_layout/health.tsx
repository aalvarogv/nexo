import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { HealthService } from "@/client"
import { HabitHistoryCard } from "@/components/Health/HabitHistoryCard"
import { HealthTrends } from "@/components/Health/HealthTrends"
import { MovementCard } from "@/components/Health/MovementCard"
import { SleepCard } from "@/components/Health/SleepCard"
import { SurfaceCard } from "@/components/ui/surface-card"

// 90 days covers the widest trend range selector (HealthTrends' 7/28/90).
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

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Health</h1>
        <p className="text-muted-foreground">
          Sleep, movement, trends and habits — synced by Baymax
        </p>
      </div>
      {isError && (
        <SurfaceCard>
          <div className="flex items-center gap-3 text-sm text-rd-muted">
            <span>Couldn't load your health data.</span>
            <button
              type="button"
              onClick={() => refetch()}
              className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
            >
              Retry
            </button>
          </div>
        </SurfaceCard>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <SleepCard samples={samples} isPending={isPending} />
        <MovementCard samples={samples} isPending={isPending} />
      </div>
      <HealthTrends samples={samples} isPending={isPending} />
      <HabitHistoryCard />
    </div>
  )
}

export const Route = createFileRoute("/_layout/health")({
  component: Health,
  head: () => ({ meta: [{ title: "Health - Nexo" }] }),
})
