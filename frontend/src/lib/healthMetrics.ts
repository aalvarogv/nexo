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
