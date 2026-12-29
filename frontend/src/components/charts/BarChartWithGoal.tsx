import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

import {
  CHART_WARNING_COLOR,
  type ChartTheme,
  chartPalette,
  prefersReducedMotion,
} from "@/components/charts/chart-theme"

export interface BarPoint {
  label: string
  value: number
  /** True marks this bar in the warning colour (e.g. a night under 6 h) instead of the accent colour. */
  warning?: boolean
}

interface BarChartWithGoalProps {
  data: BarPoint[]
  /** One-sentence summary for screen readers. */
  ariaLabel: string
  accentColor: string
  theme?: ChartTheme
  unit?: string
  goal?: number
  height?: number
  valueFormatter?: (value: number) => string
}

function defaultFormatter(unit?: string) {
  return (value: number) => (unit ? `${value} ${unit}` : `${value}`)
}

/**
 * A bar chart with an axis and an optional goal reference line (e.g. steps
 * vs. a daily step goal, hours slept vs. a sleep goal). See
 * docs/design/ui-guidelines.md §6 "Chart components".
 */
export function BarChartWithGoal({
  data,
  ariaLabel,
  accentColor,
  theme = "light",
  unit,
  goal,
  height = 180,
  valueFormatter = defaultFormatter(unit),
}: BarChartWithGoalProps) {
  const palette = chartPalette(theme)
  const animate = !prefersReducedMotion()

  return (
    <div role="img" aria-label={ariaLabel}>
      <div aria-hidden="true" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 16, right: 8, left: 0, bottom: 0 }}
          >
            <CartesianGrid vertical={false} stroke={palette.grid} />
            {goal !== undefined ? (
              <ReferenceLine
                y={goal}
                stroke={palette.average}
                strokeDasharray="4 4"
                label={{
                  value: "Goal",
                  position: "insideTopLeft",
                  fill: palette.text,
                  fontSize: 11,
                }}
              />
            ) : null}
            <XAxis
              dataKey="label"
              tickLine={false}
              axisLine={{ stroke: palette.axisLine }}
              tick={{ fill: palette.text, fontSize: 11 }}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={32}
              tick={{ fill: palette.text, fontSize: 11 }}
            />
            <Tooltip
              cursor={{ fill: palette.band }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null
                const point = payload[0].payload as BarPoint
                return (
                  <div
                    className="rounded-lg px-2.5 py-1.5 text-xs font-medium shadow-md"
                    style={{
                      backgroundColor: palette.tooltipBg,
                      color: palette.tooltipText,
                      border: `1px solid ${palette.tooltipBorder}`,
                    }}
                  >
                    <div className="opacity-70">{point.label}</div>
                    <div>{valueFormatter(point.value)}</div>
                  </div>
                )
              }}
            />
            <Bar dataKey="value" radius={3} isAnimationActive={animate}>
              {data.map((point) => (
                <Cell
                  key={point.label}
                  fill={point.warning ? CHART_WARNING_COLOR : accentColor}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
