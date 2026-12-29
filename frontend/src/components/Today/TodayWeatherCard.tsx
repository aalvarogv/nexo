import { Link } from "@tanstack/react-router"
import { Suspense } from "react"

import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Skeleton } from "@/components/ui/skeleton"
import { SurfaceCard } from "@/components/ui/surface-card"
import { useMeteoForecast } from "@/components/Weather/useMeteoForecast"
import { describeWeatherCode } from "@/components/Weather/weatherCode"
import { formatWeekdayShort } from "@/lib/format"
import { weatherNote } from "@/lib/weatherNote"

/**
 * Today's weather card: big current temperature, "feels" and Meteo's
 * rain/umbrella note at a glance, plus the next three days in one row — a
 * plain white card, no nested box inside it
 * (docs/design/ui-review-decisions.md fix pass, "Today").
 */
function TodayWeatherCardContent() {
  const { data: forecast } = useMeteoForecast()

  if (!forecast) {
    return (
      <Link to="/weather" aria-label="Weather" className="block h-full">
        <SurfaceCard className="h-full justify-center">
          <p className="text-sm text-rd-muted">
            No forecast yet — Meteo hasn't run.
          </p>
        </SurfaceCard>
      </Link>
    )
  }

  const { icon: Icon } = describeWeatherCode(forecast.current.weather_code)
  const nextDays = forecast.days.slice(0, 3)

  return (
    <Link
      to="/weather"
      aria-label={`${forecast.location.name}, today's weather`}
      className="block h-full"
    >
      <SurfaceCard className="h-full justify-between gap-2.5">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-baseline gap-1.5">
            <span className="text-5xl font-bold tracking-tight text-rd-ink">
              {Math.round(forecast.current.temperature_c)}°
            </span>
            <span className="text-[13px] text-rd-muted">
              feels {Math.round(forecast.current.apparent_temperature_c)}°
            </span>
          </div>
          <Icon
            className="size-7 shrink-0 text-rd-environment-accent"
            aria-hidden="true"
          />
        </div>
        <p className="text-[13px] text-rd-muted">{weatherNote(forecast)}</p>
        <div className="flex items-center justify-between gap-2 border-t border-rd-divider pt-2.5">
          {nextDays.map((day) => {
            const dayDesc = describeWeatherCode(day.weather_code)
            return (
              <div
                key={day.date}
                className="flex flex-1 flex-col items-center gap-0.5"
              >
                <span className="text-[11px] font-semibold text-rd-muted">
                  {formatWeekdayShort(day.date)}
                </span>
                <dayDesc.icon
                  className="size-4 text-rd-environment-accent"
                  aria-hidden="true"
                />
                <span className="text-[12px] text-rd-ink">
                  {Math.round(day.temperature_max_c)}°/
                  {Math.round(day.temperature_min_c)}°
                </span>
              </div>
            )
          })}
        </div>
      </SurfaceCard>
    </Link>
  )
}

function TodayWeatherCardFallback() {
  return <Skeleton className="h-full min-h-[190px] rounded-3xl" />
}

export function TodayWeatherCard() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<TodayWeatherCardFallback />}>
        <TodayWeatherCardContent />
      </Suspense>
    </QueryErrorCard>
  )
}
