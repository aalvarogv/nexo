import { TintCard } from "@/components/ui/tint-card"
import { WeatherCard } from "@/components/Weather/WeatherCard"

/**
 * Wraps the existing WeatherCard (untouched — see weather.spec.ts) in the
 * page's one light-tint card (ADR 0021) — weather's own "environment"
 * tokens already exist and fit this card's content naturally.
 */
export function TodayWeatherCard() {
  return (
    <TintCard section="environment" className="justify-center">
      <WeatherCard />
    </TintCard>
  )
}
