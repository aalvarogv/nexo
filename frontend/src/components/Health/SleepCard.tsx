import type { HealthSamplePublic } from "@/client"
import {
  BarChartWithGoal,
  type BarPoint,
} from "@/components/charts/BarChartWithGoal"
import { ProgressRing } from "@/components/charts/ProgressRing"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { Skeleton } from "@/components/ui/skeleton"
import { formatWeekdayShort } from "@/lib/format"
import { seriesByMetric } from "@/lib/healthMetrics"

const SLEEP_GOAL_HOURS = 8
const SLEEP_WARNING_HOURS = 6

interface SleepCardProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
}

/**
 * Sleep, the Health page's first and dark/near-black-tinted card (overnight
 * UI review, "Health"): a ring for last night's hours vs. goal, a 7-night
 * bar chart (nights under 6 h in the warning colour), and an honest note
 * that sleep stages, efficiency and bed times aren't tracked — Apple Health
 * ingestion (ADR 0017) only sends a daily sleep-minutes total, not stage
 * breakdowns or clock times, so those are a "not tracked yet" sub-state
 * rather than invented numbers.
 */
export function SleepCard({ samples, isPending }: SleepCardProps) {
  const series = seriesByMetric(samples ?? [], "sleep_minutes", 7)
  const lastNight = series[series.length - 1]
  const hoursLastNight = lastNight ? lastNight.value / 60 : 0
  const percent = Math.min(100, (hoursLastNight / SLEEP_GOAL_HOURS) * 100)

  const bars: BarPoint[] = series.map((sample) => {
    const hours = Math.round((sample.value / 60) * 10) / 10
    return {
      label: formatWeekdayShort(sample.day),
      value: hours,
      warning: hours < SLEEP_WARNING_HOURS,
    }
  })

  if (isPending) {
    return (
      <DarkSectionCard section="health">
        <Skeleton className="h-56 w-full bg-white/10" />
      </DarkSectionCard>
    )
  }

  return (
    <DarkSectionCard section="health">
      <DarkSectionCardHeader title="Sleep" />
      {!lastNight ? (
        <p className="text-sm text-white/80">No sleep data synced yet.</p>
      ) : (
        <>
          <div className="flex items-center gap-5">
            <ProgressRing
              size={64}
              percent={percent}
              value={`${hoursLastNight.toFixed(1)} h`}
              label={`of ${SLEEP_GOAL_HOURS} h goal`}
              ariaLabel={`Slept ${hoursLastNight.toFixed(1)} hours last night, ${Math.round(percent)}% of your ${SLEEP_GOAL_HOURS}-hour goal`}
              accentColor="#ffffff"
              theme="dark"
            />
            <p className="text-xs text-white/70">
              Sleep stages, efficiency and bed times aren't tracked yet — Apple
              Health sync only sends a nightly total for now.
            </p>
          </div>
          <div className="mt-2">
            <BarChartWithGoal
              data={bars}
              ariaLabel={`Sleep over the last ${bars.length} nights, goal ${SLEEP_GOAL_HOURS} hours, nights under ${SLEEP_WARNING_HOURS} hours marked`}
              accentColor="#ffffff"
              theme="dark"
              unit="h"
              goal={SLEEP_GOAL_HOURS}
              height={72}
            />
          </div>
        </>
      )}
    </DarkSectionCard>
  )
}
