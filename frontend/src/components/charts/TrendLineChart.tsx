import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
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

export interface TrendPoint {
  /** x-axis tick label, e.g. a short date or weekday. */
  label: string
  value: number
  /** Marks this point as "today" — gets its own dot and an inline value label. */
  isToday?: boolean
}

interface TrendLineChartProps {
  data: TrendPoint[]
  /** One-sentence summary for screen readers, e.g. "7-night sleep average 6.2 hours, below your 7.5-hour goal". */
  ariaLabel: string
  /** CSS colour (a `var(--rd-<section>-accent)` token, usually) for the line and its dots. */
  accentColor: string
  theme?: ChartTheme
  unit?: string
  /** Shaded band for the "usual" range; points outside it are marked out-of-range. */
  usualRange?: [number, number]
  /** Dashed reference line; omit to skip it. */
  average?: number
  height?: number
  valueFormatter?: (value: number) => string
}

function defaultFormatter(unit?: string) {
  return (value: number) =>
    unit ? `${value}${unit.startsWith("%") ? "" : " "}${unit}` : `${value}`
}

/**
 * A trend line with axes, gridlines, a usual-range band, a dashed average
 * line, out-of-range points marked (hollow warning-coloured ring — shape,
 * not only colour, per §8), today's value labelled inline, and a per-point
 * tooltip. See docs/design/ui-guidelines.md §6 "Chart components".
 */
export function TrendLineChart({
  data,
  ariaLabel,
  accentColor,
  theme = "light",
  unit,
  usualRange,
  average,
  height = 220,
  valueFormatter = defaultFormatter(unit),
}: TrendLineChartProps) {
  const palette = chartPalette(theme)
  const animate = !prefersReducedMotion()
  const isOutOfRange = (value: number) =>
    usualRange ? value < usualRange[0] || value > usualRange[1] : false

  return (
    <div role="img" aria-label={ariaLabel}>
      <div aria-hidden="true" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={data}
            margin={{ top: 16, right: 12, left: 0, bottom: 0 }}
          >
            <CartesianGrid vertical={false} stroke={palette.grid} />
            {usualRange ? (
              <ReferenceArea
                y1={usualRange[0]}
                y2={usualRange[1]}
                fill={palette.band}
                stroke="none"
              />
            ) : null}
            {average !== undefined ? (
              <ReferenceLine
                y={average}
                stroke={palette.average}
                strokeDasharray="4 4"
                label={{
                  value: "Average",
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
              width={36}
              tick={{ fill: palette.text, fontSize: 11 }}
              unit={unit?.startsWith("%") ? "%" : undefined}
            />
            <Tooltip
              cursor={{ stroke: palette.axisLine }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null
                const point = payload[0].payload as TrendPoint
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
            <Line
              dataKey="value"
              stroke={accentColor}
              strokeWidth={2}
              isAnimationActive={animate}
              dot={(props: {
                cx?: number
                cy?: number
                payload?: TrendPoint
                index?: number
              }) => {
                const { cx, cy, payload, index } = props
                if (cx === undefined || cy === undefined || !payload)
                  return <g key={`trend-dot-${index}`} />
                const outOfRange = isOutOfRange(payload.value)
                const key = `trend-dot-${index}`
                if (payload.isToday) {
                  return (
                    <g key={key}>
                      <circle
                        cx={cx}
                        cy={cy}
                        r={5}
                        fill={accentColor}
                        stroke={palette.tooltipBg}
                        strokeWidth={2}
                      />
                      <text
                        x={cx}
                        y={cy - 12}
                        textAnchor="middle"
                        fontSize={11}
                        fontWeight={700}
                        fill={palette.text}
                      >
                        {valueFormatter(payload.value)}
                      </text>
                    </g>
                  )
                }
                if (outOfRange) {
                  return (
                    <circle
                      key={key}
                      cx={cx}
                      cy={cy}
                      r={5}
                      fill="none"
                      stroke={CHART_WARNING_COLOR}
                      strokeWidth={2}
                    />
                  )
                }
                return (
                  <circle
                    key={key}
                    cx={cx}
                    cy={cy}
                    r={2.5}
                    fill={accentColor}
                  />
                )
              }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
