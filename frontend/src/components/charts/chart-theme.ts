/**
 * Shared palette and helpers for the three chart primitives (trend line,
 * bar + goal, progress ring). Each supports light / dark / tint, since a
 * section page can host any of them inside a plain white card, the
 * near-black section-tinted card, or the light tint card (ADR 0021) — the
 * shadcn `ChartContainer` in `components/ui/chart.tsx` hardcodes light-mode
 * axis/grid colours, so these read their own palette instead of that one.
 */

export type ChartTheme = "light" | "dark" | "tint"

export interface ChartPalette {
  text: string
  grid: string
  axisLine: string
  band: string
  average: string
  tooltipBg: string
  tooltipText: string
  tooltipBorder: string
}

const PALETTES: Record<ChartTheme, ChartPalette> = {
  light: {
    text: "var(--rd-muted)",
    grid: "var(--rd-divider)",
    axisLine: "var(--rd-divider)",
    band: "var(--rd-surface-subtle)",
    average: "var(--rd-ink-2)",
    tooltipBg: "var(--rd-surface)",
    tooltipText: "var(--rd-ink)",
    tooltipBorder: "var(--rd-divider)",
  },
  dark: {
    text: "rgba(255, 255, 255, 0.72)",
    grid: "rgba(255, 255, 255, 0.14)",
    axisLine: "rgba(255, 255, 255, 0.24)",
    band: "rgba(255, 255, 255, 0.10)",
    average: "rgba(255, 255, 255, 0.55)",
    tooltipBg: "var(--rd-ink)",
    tooltipText: "#ffffff",
    tooltipBorder: "rgba(255, 255, 255, 0.18)",
  },
  tint: {
    text: "var(--rd-ink-2)",
    grid: "rgba(27, 27, 31, 0.12)",
    axisLine: "rgba(27, 27, 31, 0.2)",
    band: "rgba(27, 27, 31, 0.07)",
    average: "var(--rd-ink-2)",
    tooltipBg: "var(--rd-surface)",
    tooltipText: "var(--rd-ink)",
    tooltipBorder: "var(--rd-divider)",
  },
}

export function chartPalette(theme: ChartTheme): ChartPalette {
  return PALETTES[theme]
}

/** Out-of-range points and bars marked over the goal always use this — never a section colour (§3, "Status"). */
export const CHART_WARNING_COLOR = "#D9381F"

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  )
}
