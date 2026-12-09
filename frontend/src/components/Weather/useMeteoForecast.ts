import type { Query } from "@tanstack/react-query"
import { useSuspenseQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { useEffect, useRef } from "react"
import type { MeteoForecastPublic } from "@/client"
import { AgentsService } from "@/client"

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

// Shared by WeatherCard and WeatherView so both cache the forecast under the
// same query key through the same fetch function, and so both treat "no
// successful run yet" (a 404, cached as `null`) the same way: a loading
// state to poll through, never the generic error fallback.
export function useMeteoForecast() {
  useRefreshOnce()
  const startedAtRef = useRef(Date.now())

  return useSuspenseQuery({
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
}
