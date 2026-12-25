import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"

import type { HealthSamplePublic } from "@/client"
import {
  type ChartConfig,
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatWeekdayShort } from "@/lib/format"
import { seriesByMetric } from "@/lib/healthMetrics"

const chartConfig = {
  hours: {
    label: "Sleep (hours)",
    color: "var(--rd-health-accent)",
  },
} satisfies ChartConfig

interface SleepChartProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
}

export function SleepChart({ samples, isPending }: SleepChartProps) {
  const series = seriesByMetric(samples ?? [], "sleep_minutes", 7)
  const data = series.map((sample) => ({
    day: sample.day,
    dayLabel: formatWeekdayShort(sample.day),
    hours: Math.round((sample.value / 60) * 10) / 10,
  }))

  return (
    <SurfaceCard className="lg:flex-1">
      <SurfaceCardHeader title="Sleep, last 7 days" />
      {isPending ? (
        <div className="h-44 animate-pulse rounded-2xl bg-rd-divider" />
      ) : data.length === 0 ? (
        <p className="text-sm text-rd-muted">No sleep data yet.</p>
      ) : (
        <ChartContainer
          config={chartConfig}
          className="aspect-auto h-44 w-full"
        >
          <BarChart data={data} margin={{ left: 0, right: 8, top: 8 }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis
              dataKey="dayLabel"
              tickLine={false}
              axisLine={false}
              fontSize={11}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={28}
              fontSize={11}
              unit="h"
            />
            <ChartTooltip
              content={<ChartTooltipContent labelKey="dayLabel" />}
            />
            <Bar dataKey="hours" fill="var(--color-hours)" radius={4} />
          </BarChart>
        </ChartContainer>
      )}
    </SurfaceCard>
  )
}
