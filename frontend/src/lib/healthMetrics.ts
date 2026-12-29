import type { HealthSamplePublic } from "@/client"
import { formatNumber } from "@/lib/format"

// Matches HEALTH_METRIC_RANGES in backend/app/models.py — the only metrics
// the ingestion endpoint accepts.
export const HEALTH_METRICS = [
  "steps",
  "active_energy_kcal",
  "exercise_minutes",
  "sleep_minutes",
  "resting_heart_rate",
  "hrv_ms",
] as const

export type HealthMetric = (typeof HEALTH_METRICS)[number]

export const HEALTH_METRIC_LABELS: Record<HealthMetric, string> = {
  steps: "Steps",
  active_energy_kcal: "Active energy",
  exercise_minutes: "Exercise",
  sleep_minutes: "Sleep",
  resting_heart_rate: "Resting HR",
  hrv_ms: "HRV",
}

export function formatHealthValue(metric: HealthMetric, value: number): string {
  switch (metric) {
    case "sleep_minutes":
      return `${(value / 60).toFixed(1)} h`
    case "active_energy_kcal":
      return `${Math.round(value)} kcal`
    case "exercise_minutes":
      return `${Math.round(value)} min`
    case "resting_heart_rate":
      return `${Math.round(value)} bpm`
    case "hrv_ms":
      return `${Math.round(value)} ms`
    case "steps":
      return formatNumber(Math.round(value))
  }
}

// Samples come back sorted by day desc then metric, so the first match for
// a metric is already its most recent day.
export function latestByMetric(
  samples: HealthSamplePublic[],
): Partial<Record<HealthMetric, HealthSamplePublic>> {
  const result: Partial<Record<HealthMetric, HealthSamplePublic>> = {}
  for (const sample of samples) {
    const metric = sample.metric as HealthMetric
    if (
      !result[metric] &&
      (HEALTH_METRICS as readonly string[]).includes(metric)
    ) {
      result[metric] = sample
    }
  }
  return result
}

export function seriesByMetric(
  samples: HealthSamplePublic[],
  metric: HealthMetric,
  days: number,
): HealthSamplePublic[] {
  return samples
    .filter((s) => s.metric === metric)
    .slice(0, days)
    .sort((a, b) => a.day.localeCompare(b.day))
}

export interface TrendSummary {
  avg: number
  min: number
  max: number
  /** Mean ± 1 standard deviation, clamped to [min, max] — a simple, honest
   * "usual range" since no per-metric reference range is configured yet. */
  usualRange: [number, number]
}

/** Avg/min/max/usual-range over a series of raw values. Empty input returns
 * all zeros — callers should check `values.length` before trusting this. */
export function summarizeTrend(values: number[]): TrendSummary {
  if (values.length === 0) {
    return { avg: 0, min: 0, max: 0, usualRange: [0, 0] }
  }
  const avg = values.reduce((sum, v) => sum + v, 0) / values.length
  const min = Math.min(...values)
  const max = Math.max(...values)
  const variance =
    values.reduce((sum, v) => sum + (v - avg) ** 2, 0) / values.length
  const stdDev = Math.sqrt(variance)
  return {
    avg,
    min,
    max,
    usualRange: [Math.max(min, avg - stdDev), Math.min(max, avg + stdDev)],
  }
}
