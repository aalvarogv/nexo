import type { HealthSamplePublic } from "@/client"
import { HeroCard } from "@/components/ui/hero-card"
import { formatHealthValue, latestByMetric } from "@/lib/healthMetrics"

interface HealthHeroProps {
  samples: HealthSamplePublic[] | undefined
  isPending: boolean
}

export function HealthHero({ samples, isPending }: HealthHeroProps) {
  const latest = latestByMetric(samples ?? [])
  const steps = latest.steps

  if (isPending) {
    return (
      <HeroCard section="health" kicker="Today">
        <div className="mt-auto h-10 w-40 animate-pulse rounded-lg bg-white/20" />
      </HeroCard>
    )
  }

  if (!steps) {
    return (
      <HeroCard section="health" kicker="Today">
        <p className="mt-auto text-sm text-white/85">
          No health data synced yet. Baymax fills this in once Apple Health data
          starts arriving.
        </p>
      </HeroCard>
    )
  }

  const parts = [
    latest.active_energy_kcal &&
      formatHealthValue("active_energy_kcal", latest.active_energy_kcal.value),
    latest.sleep_minutes &&
      `${formatHealthValue("sleep_minutes", latest.sleep_minutes.value)} sleep`,
  ].filter(Boolean)

  return (
    <HeroCard section="health" kicker="Today">
      <div className="flex items-baseline gap-2.5">
        <span className="text-6xl font-bold tracking-tight">
          {formatHealthValue("steps", steps.value)}
        </span>
        <span className="text-base text-white/85">steps</span>
      </div>
      {parts.length > 0 && (
        <p className="mt-2 text-sm text-white/80">{parts.join(" · ")}</p>
      )}
    </HeroCard>
  )
}
