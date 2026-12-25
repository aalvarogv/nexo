import type { Query } from "@tanstack/react-query"
import { useSuspenseQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { useRef } from "react"
import type { MeteoForecastPublic } from "@/client"
import { AgentsService } from "@/client"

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

// Shared by WeatherCard and WeatherView so both cache the forecast under the
// same query key through the same fetch function, and so both treat "no
// successful run yet" (a 404, cached as `null`) the same way: a loading
// state to poll through, never the generic error fallback.
//
// No refresh-on-open here: Meteo's own schedule (two daily slots plus one
// retry on failure, see docs/agents/meteo.md) is the only thing that
// fetches from Open-Meteo — an extra background run per screen visit would
// undermine that, on a free API that's already rate-limiting Nexo.
export function useMeteoForecast() {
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
