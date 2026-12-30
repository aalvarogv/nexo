import type { HealthSamplePublic } from "@/client"
import {
  TrendLineChart,
  type TrendPoint,
} from "@/components/charts/TrendLineChart"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { HeroCard } from "@/components/ui/hero-card"
import { SegmentedControl } from "@/components/ui/segmented-control"
import { Skeleton } from "@/components/ui/skeleton"
import { TintCard, TintCardHeader } from "@/components/ui/tint-card"
import { formatShortDate } from "@/lib/format"
import {
  type HealthMetric,
  seriesByMetric,
  summarizeTrend,
} from "@/lib/healthMetrics"

export type RangeDays = 7 | 28 | 90
const RANGE_OPTIONS: { value: `${RangeDays}`; label: string }[] = [
  { value: "7", label: "7 d" },
  { value: "28", label: "28 d" },
  { value: "90", label: "90 d" },
]

/** The trend cards' shared 7/28/90-day range control — lives in the page's
 * title row (`OneScreenPage`'s `controls`), state owned by the page so the
 * trend cards can sit beside Sleep and Movement in one row instead of
 * needing a row of their own just for this control. */
export function HealthRangeSwitcher({
  range,
  onChange,
}: {
  range: RangeDays
  onChange: (range: RangeDays) => void
}) {
  return (
    <SegmentedControl
      label="Trend range"
      options={RANGE_OPTIONS}
      value={`${range}` as `${RangeDays}`}
      onChange={(value) => onChange(Number(value) as RangeDays)}
    />
  )
}

interface HealthTrendsProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
  days: RangeDays
}

function toTrendPoints(samples: HealthSamplePublic[]): TrendPoint[] {
  return samples.map((sample, index) => ({
    label: formatShortDate(sample.day),
    value: sample.value,
    isToday: index === samples.length - 1,
  }))
}

function SummaryLine({ values, unit }: { values: number[]; unit: string }) {
  if (values.length === 0) return null
  const { avg, min, max } = summarizeTrend(values)
  return (
    <p className="text-xs opacity-80">
      Avg {avg.toFixed(0)} {unit} · {min.toFixed(0)}–{max.toFixed(0)} {unit}{" "}
      range
    </p>
  )
}

/**
 * The three trend cards (28-day default; the page's `HealthRangeSwitcher`
 * also offers 7/90): HRV (green gradient), resting heart rate (dark/
 * near-black tinted) and steps (mint tint) — a deliberate per-section
 * override of ADR 0021's "exactly one dark card" default, matching the
 * overnight UI review's explicit colours for Health. Renders as three
 * siblings (no wrapping grid of its own) so the page can place them beside
 * Sleep and Movement in one row.
 */
export function HealthTrends({ samples, isPending, days }: HealthTrendsProps) {
  const hrv = seriesByMetric(samples ?? [], "hrv_ms", days)
  const restingHr = seriesByMetric(samples ?? [], "resting_heart_rate", days)
  const steps = seriesByMetric(samples ?? [], "steps", days)

  if (isPending) {
    return (
      <>
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-full w-full" />
        ))}
      </>
    )
  }

  const metricSummary = (
    metric: HealthMetric,
    series: HealthSamplePublic[],
  ) => {
    const values = series.map((s) => s.value)
    const { avg, usualRange } = summarizeTrend(values)
    return {
      values,
      usualRange: values.length > 0 ? usualRange : undefined,
      average: values.length > 0 ? avg : undefined,
      ariaLabelSuffix:
        values.length === 0
          ? `no ${metric} data for the last ${days} days`
          : `average ${avg.toFixed(0)} over the last ${days} days`,
    }
  }

  const hrvSummary = metricSummary("hrv_ms", hrv)
  const hrSummary = metricSummary("resting_heart_rate", restingHr)
  const stepsSummary = metricSummary("steps", steps)

  return (
    <>
      <HeroCard section="health" kicker="HRV" className="min-h-0">
        <p className="text-xs opacity-80">Last {days} days</p>
        {hrv.length === 0 ? (
          <p className="text-sm text-white/80">Not tracked yet.</p>
        ) : (
          <>
            <TrendLineChart
              data={toTrendPoints(hrv)}
              ariaLabel={`Heart rate variability trend, ${hrvSummary.ariaLabelSuffix}`}
              accentColor="#ffffff"
              theme="dark"
              unit="ms"
              usualRange={hrvSummary.usualRange}
              average={hrvSummary.average}
              height={80}
            />
            <SummaryLine values={hrvSummary.values} unit="ms" />
          </>
        )}
      </HeroCard>

      <DarkSectionCard section="health">
        <DarkSectionCardHeader title="Resting heart rate" />
        <p className="text-xs text-white/70">Last {days} days</p>
        {restingHr.length === 0 ? (
          <p className="text-sm text-white/80">Not tracked yet.</p>
        ) : (
          <>
            <TrendLineChart
              data={toTrendPoints(restingHr)}
              ariaLabel={`Resting heart rate trend, ${hrSummary.ariaLabelSuffix}`}
              accentColor="#ffffff"
              theme="dark"
              unit="bpm"
              usualRange={hrSummary.usualRange}
              average={hrSummary.average}
              height={80}
            />
            <SummaryLine values={hrSummary.values} unit="bpm" />
          </>
        )}
      </DarkSectionCard>

      <TintCard section="health">
        <TintCardHeader title="Steps" />
        <p className="text-xs opacity-70">Last {days} days</p>
        {steps.length === 0 ? (
          <p className="text-sm text-rd-muted">Not tracked yet.</p>
        ) : (
          <>
            <TrendLineChart
              data={toTrendPoints(steps)}
              ariaLabel={`Steps trend, ${stepsSummary.ariaLabelSuffix}`}
              accentColor="var(--rd-health-strong)"
              theme="tint"
              usualRange={stepsSummary.usualRange}
              average={stepsSummary.average}
              height={80}
            />
            <SummaryLine values={stepsSummary.values} unit="steps" />
          </>
        )}
      </TintCard>
    </>
  )
}
