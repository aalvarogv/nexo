import { useSuspenseQuery } from "@tanstack/react-query"

import { AgentsService } from "@/client"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { formatNumber } from "@/lib/format"

function costUsageQueryOptions() {
  return {
    queryKey: ["agents", "cost-usage"],
    queryFn: async () => (await AgentsService.readCostUsage()).data,
  }
}

/**
 * Spend is always €0.00 — Nexo never calls a paid API — but not every
 * free-tier limit the review named has a real data source yet (GitHub
 * Actions minutes, Neon storage, Render hours): those show "Not tracked
 * yet" instead of a fabricated number or percentage (nexo#67). See
 * app.agents.core.cost_usage on the backend.
 */
function CostUsageCard() {
  const { data } = useSuspenseQuery(costUsageQueryOptions())

  return (
    <DarkSectionCard section="agents">
      <DarkSectionCardHeader title="Cost and usage" />
      <p className="text-3xl font-bold tracking-tight">
        €{data.euros_spent_this_month.toFixed(2)}
        <span className="ml-2 text-sm font-medium text-white/70">
          this month
        </span>
      </p>
      <dl className="mt-3 flex flex-col gap-2 text-sm">
        {data.metrics.map((metric) => (
          <div
            key={metric.name}
            className="flex items-center justify-between border-t border-white/10 pt-2 first:border-t-0 first:pt-0"
          >
            <dt className="text-white/80">{metric.name}</dt>
            <dd className="font-semibold">
              {metric.tracked && metric.value !== null ? (
                `${formatNumber(metric.value)} ${metric.unit}`
              ) : (
                <span className="text-white/50">Not tracked yet</span>
              )}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-white/60">
        No fixed limit is configured yet for any metric above, so there is no
        automatic 80% warning.
      </p>
    </DarkSectionCard>
  )
}

export { CostUsageCard }
