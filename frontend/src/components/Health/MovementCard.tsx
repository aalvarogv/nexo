import type { HealthSamplePublic } from "@/client"
import {
  BarChartWithGoal,
  type BarPoint,
} from "@/components/charts/BarChartWithGoal"
import { ProgressRing } from "@/components/charts/ProgressRing"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatNumber, formatWeekdayShort } from "@/lib/format"
import { seriesByMetric } from "@/lib/healthMetrics"

const STEPS_GOAL = 10_000

interface MovementCardProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
}

/** Movement, beside Sleep (plain white card): today's steps ring plus a
 * 14-day bar chart with a goal line. */
export function MovementCard({ samples, isPending }: MovementCardProps) {
  const series = seriesByMetric(samples ?? [], "steps", 14)
  const today = series[series.length - 1]
  const steps = today?.value ?? 0
  const percent = Math.min(100, (steps / STEPS_GOAL) * 100)

  const bars: BarPoint[] = series.map((sample) => ({
    label: formatWeekdayShort(sample.day),
    value: Math.round(sample.value),
    warning: false,
  }))

  if (isPending) {
    return (
      <SurfaceCard>
        <Skeleton className="h-56 w-full" />
      </SurfaceCard>
    )
  }

  return (
    <SurfaceCard>
      <SurfaceCardHeader title="Movement" />
      {!today ? (
        <p className="text-sm text-rd-muted">No steps data synced yet.</p>
      ) : (
        <>
          <ProgressRing
            size={64}
            percent={percent}
            value={formatNumber(Math.round(steps))}
            label={`of ${formatNumber(STEPS_GOAL)} goal`}
            ariaLabel={`${formatNumber(Math.round(steps))} steps today, ${Math.round(percent)}% of your ${formatNumber(STEPS_GOAL)}-step goal`}
            accentColor="var(--rd-health-accent)"
            theme="light"
          />
          <div className="mt-2">
            <BarChartWithGoal
              data={bars}
              ariaLabel={`Steps over the last ${bars.length} days, goal ${formatNumber(STEPS_GOAL)} steps a day`}
              accentColor="var(--rd-health-accent)"
              unit="steps"
              goal={STEPS_GOAL}
              height={72}
            />
          </div>
        </>
      )}
    </SurfaceCard>
  )
}
