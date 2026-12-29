import type { MeteoForecastPublic } from "@/client"
import { describeWeatherCode } from "@/components/Weather/weatherCode"

/**
 * Short rain/umbrella note from today's forecast, shared by the weather
 * card and Today's own subline so both say the same thing
 * (docs/design/ui-review-decisions.md fix pass, "Today").
 */
export function weatherNote(forecast: MeteoForecastPublic): string {
  const today = forecast.days[0]
  if (!today) return "No forecast yet"
  const pct = today.precipitation_probability_max_pct
  if (pct >= 60) return `${pct}% chance of rain — bring an umbrella`
  if (pct >= 30) return `${pct}% chance of rain`
  return describeWeatherCode(forecast.current.weather_code).label
}
