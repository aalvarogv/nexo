import { Link } from "@tanstack/react-router"
import { Suspense } from "react"
import { MetricCard, MetricCardSkeleton } from "@/components/Common/MetricCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { useMeteoForecast } from "./useMeteoForecast"
import { describeWeatherCode } from "./weatherCode"

function formatAge(finishedAt: string): string {
  const minutes = Math.max(
    0,
    Math.round((Date.now() - new Date(finishedAt).getTime()) / 60_000),
  )
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes}m ago`
  return `${Math.round(minutes / 60)}h ago`
}

function WeatherCardContent() {
  const { data: forecast } = useMeteoForecast()

  if (!forecast) {
    return (
      <Link to="/weather" className="flex flex-col gap-2">
        <h2 className="text-sm font-medium text-muted-foreground">Weather</h2>
        <MetricCardSkeleton />
      </Link>
    )
  }

  const { icon: Icon, label } = describeWeatherCode(
    forecast.current.weather_code,
  )
  const today = forecast.days[0]

  return (
    <Link to="/weather" className="flex flex-col gap-2">
      <h2 className="text-sm font-medium text-muted-foreground">
        {forecast.location.name}, today
      </h2>
      <MetricCard
        domain="weather"
        icon={Icon}
        label="Now"
        value={Math.round(forecast.current.temperature_c)}
        suffix="°C"
        context={`${label} · ${Math.round(today.temperature_min_c)}° / ${Math.round(today.temperature_max_c)}° · Updated ${formatAge(forecast.finished_at)}${forecast.provider === "met-norway" ? " · via MET Norway" : ""}`}
      />
    </Link>
  )
}

function WeatherCardFallback() {
  return (
    <>
      <h2 className="text-sm font-medium text-muted-foreground">Weather</h2>
      <MetricCardSkeleton />
    </>
  )
}

export function WeatherCard() {
  return (
    <div className="flex flex-col gap-2">
      <QueryErrorCard>
        <Suspense fallback={<WeatherCardFallback />}>
          <WeatherCardContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
