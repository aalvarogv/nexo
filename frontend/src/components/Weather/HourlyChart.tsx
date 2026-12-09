import { Bar, CartesianGrid, ComposedChart, Line, XAxis, YAxis } from "recharts"
import type { HourlyForecast } from "@/client"
import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart"

const chartConfig = {
  temperature_c: {
    label: "Temperature (°C)",
    color: "var(--color-domain-weather)",
  },
  apparent_temperature_c: {
    label: "Feels like (°C)",
    color: "var(--color-domain-weather)",
  },
  precipitation_probability_pct: {
    label: "Rain probability (%)",
    color: "var(--muted-foreground)",
  },
} satisfies ChartConfig

// Naive local-time strings from the backend (e.g. "2026-06-15T14:00:00"),
// already in the location's timezone — never parsed as a Date, so the
// device's own timezone never enters the picture.
function formatHour(time: string): string {
  return time.slice(11, 16)
}

export function HourlyChart({ hourly }: { hourly: HourlyForecast[] }) {
  const data = hourly.map((hour) => ({
    ...hour,
    hourLabel: formatHour(hour.time),
  }))
  // Ticks every 3 hours so labels stay readable on a 390px screen.
  const ticks = data
    .filter(
      (hour) =>
        hour.hourLabel.endsWith(":00") &&
        Number(hour.hourLabel.slice(0, 2)) % 3 === 0,
    )
    .map((hour) => hour.hourLabel)

  return (
    <ChartContainer config={chartConfig} className="aspect-auto h-56 w-full">
      <ComposedChart data={data} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis
          dataKey="hourLabel"
          ticks={ticks}
          interval="preserveStartEnd"
          tickLine={false}
          axisLine={false}
          fontSize={11}
        />
        <YAxis
          yAxisId="temperature"
          tickLine={false}
          axisLine={false}
          width={36}
          fontSize={11}
          unit="°"
        />
        <YAxis
          yAxisId="precipitation"
          orientation="right"
          domain={[0, 100]}
          tickLine={false}
          axisLine={false}
          width={32}
          fontSize={11}
          unit="%"
        />
        <ChartTooltip content={<ChartTooltipContent labelKey="hourLabel" />} />
        <ChartLegend content={<ChartLegendContent />} />
        <Bar
          yAxisId="precipitation"
          dataKey="precipitation_probability_pct"
          fill="var(--color-precipitation_probability_pct)"
          radius={2}
          opacity={0.5}
        />
        <Line
          yAxisId="temperature"
          dataKey="temperature_c"
          stroke="var(--color-temperature_c)"
          strokeWidth={2}
          dot={false}
        />
        <Line
          yAxisId="temperature"
          dataKey="apparent_temperature_c"
          stroke="var(--color-apparent_temperature_c)"
          strokeWidth={1.5}
          strokeDasharray="4 3"
          dot={false}
        />
      </ComposedChart>
    </ChartContainer>
  )
}
