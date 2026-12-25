import type { HealthSamplePublic } from "@/client"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatRelativeTime } from "@/lib/format"
import {
  formatHealthValue,
  HEALTH_METRIC_LABELS,
  HEALTH_METRICS,
  latestByMetric,
} from "@/lib/healthMetrics"

interface HealthMetricsGridProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
}

export function HealthMetricsGrid({
  samples,
  isPending,
}: HealthMetricsGridProps) {
  const latest = latestByMetric(samples ?? [])

  return (
    <SurfaceCard>
      <SurfaceCardHeader title="This week" />
      {isPending ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => (
            <div
              key={i}
              className="h-20 animate-pulse rounded-2xl bg-rd-divider"
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {HEALTH_METRICS.map((metric) => {
            const sample = latest[metric]
            return (
              <div key={metric} className="rounded-2xl bg-rd-health-tint p-3.5">
                <div className="text-xs font-semibold text-rd-health-strong">
                  {HEALTH_METRIC_LABELS[metric]}
                </div>
                {sample ? (
                  <>
                    <div className="mt-1 text-2xl font-bold text-rd-ink">
                      {formatHealthValue(metric, sample.value)}
                    </div>
                    <div className="text-[11px] text-rd-muted">
                      {formatRelativeTime(sample.received_at)}
                    </div>
                  </>
                ) : (
                  <div className="mt-1 text-sm text-rd-muted">No data yet</div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </SurfaceCard>
  )
}
