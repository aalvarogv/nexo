import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { HealthService } from "@/client"
import { HabitList } from "@/components/Habits/HabitList"
import { HealthHero } from "@/components/Health/HealthHero"
import { HealthMetricsGrid } from "@/components/Health/HealthMetricsGrid"
import { SleepChart } from "@/components/Health/SleepChart"
import { TrainingPlaceholder } from "@/components/Health/TrainingPlaceholder"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"

const SAMPLE_DAYS = 14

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
          Habits, and Apple Health data synced by Baymax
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
      <HealthHero samples={samples} isPending={isPending} />
      <HealthMetricsGrid samples={samples} isPending={isPending} />
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        <SleepChart samples={samples} isPending={isPending} />
        <TrainingPlaceholder />
      </div>
      <SurfaceCard>
        <SurfaceCardHeader title="Habits" />
        <HabitList />
      </SurfaceCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/health")({
  component: Health,
  head: () => ({ meta: [{ title: "Health - Nexo" }] }),
})
