import type { Query } from "@tanstack/react-query"
import { useSuspenseQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { Suspense, useEffect, useRef } from "react"
import type { MeteoForecastPublic } from "@/client"
import { AgentsService } from "@/client"
import { MetricCard, MetricCardSkeleton } from "@/components/Common/MetricCard"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { describeWeatherCode } from "./weatherCode"

const METEO_SLUG = "meteo"
const POLL_INTERVAL_MS = 4000
const POLL_TIMEOUT_MS = 2 * 60 * 1000

function isNotFoundError(error: unknown): boolean {
  return error instanceof AxiosError && error.response?.status === 404
}

// `null` means "agent seeded, no successful run yet" (new database, first
// deploy): a normal state to poll through, not an error.
async function fetchMeteoForecast(): Promise<MeteoForecastPublic | null> {
  try {
    return (await AgentsService.readMeteoForecast()).data
  } catch (error) {
    if (isNotFoundError(error)) return null
    throw error
  }
}

function formatAge(finishedAt: string): string {
  const minutes = Math.max(
    0,
    Math.round((Date.now() - new Date(finishedAt).getTime()) / 60_000),
  )
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes}m ago`
  return `${Math.round(minutes / 60)}h ago`
}

// Calls refresh once per screen load (fire-and-forget: whether it actually
// triggers a run is the backend's call, based on staleness and cooldown).
function useRefreshOnce() {
  const calledRef = useRef(false)
  useEffect(() => {
    if (calledRef.current) return
    calledRef.current = true
    AgentsService.refreshAgent({ path: { slug: METEO_SLUG } }).catch(() => {})
  }, [])
}

function WeatherCardContent() {
  useRefreshOnce()
  const startedAtRef = useRef(Date.now())

  const { data: forecast } = useSuspenseQuery({
    queryFn: fetchMeteoForecast,
    queryKey: ["meteo-forecast"],
    refetchInterval: (query: Query<MeteoForecastPublic | null>) => {
      const data = query.state.data
      const waitingOrRunning = data === null || data?.is_running === true
      if (!waitingOrRunning) return false
      if (Date.now() - startedAtRef.current > POLL_TIMEOUT_MS) return false
      return POLL_INTERVAL_MS
    },
    refetchIntervalInBackground: false,
  })

  if (!forecast) {
    return (
      <>
        <h2 className="text-sm font-medium text-muted-foreground">Weather</h2>
        <MetricCardSkeleton />
      </>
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
        context={`${label} · ${Math.round(today.temperature_min_c)}° / ${Math.round(today.temperature_max_c)}° · Updated ${formatAge(forecast.finished_at)}`}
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
