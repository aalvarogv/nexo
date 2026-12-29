import {
  type ChartTheme,
  chartPalette,
  prefersReducedMotion,
} from "@/components/charts/chart-theme"

interface ProgressRingProps {
  /** 0-100. Values outside that range are clamped. */
  percent: number
  /** Centred inside the ring, e.g. "5.8 h" or "40%". */
  value: string
  /** Small caption under the value, e.g. "of 7.5 h goal". */
  label?: string
  ariaLabel: string
  accentColor: string
  theme?: ChartTheme
  size?: number
  strokeWidth?: number
}

/** A progress ring (e.g. sleep hours vs. goal, steps vs. goal). See docs/design/ui-guidelines.md §6 "Chart components". */
export function ProgressRing({
  percent,
  value,
  label,
  ariaLabel,
  accentColor,
  theme = "light",
  size = 120,
  strokeWidth = 10,
}: ProgressRingProps) {
  const palette = chartPalette(theme)
  const clamped = Math.min(100, Math.max(0, percent))
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const offset = circumference * (1 - clamped / 100)
  const animate = !prefersReducedMotion()

  return (
    <div
      role="img"
      aria-label={ariaLabel}
      className="relative inline-flex items-center justify-center"
    >
      <svg width={size} height={size} aria-hidden="true" className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={palette.grid}
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={accentColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={
            animate ? { transition: "stroke-dashoffset 400ms ease" } : undefined
          }
        />
      </svg>
      <div
        aria-hidden="true"
        className="absolute flex flex-col items-center justify-center text-center"
      >
        <span
          className="text-xl font-bold"
          style={{ color: palette.tooltipText }}
        >
          {value}
        </span>
        {label ? (
          <span className="text-[11px]" style={{ color: palette.text }}>
            {label}
          </span>
        ) : null}
      </div>
    </div>
  )
}
