import { SurfaceCard } from "@/components/ui/surface-card"
import { WeatherCard } from "@/components/Weather/WeatherCard"

/** Wraps the existing WeatherCard (untouched — see weather.spec.ts) in the bento's plain card shell. */
export function TodayWeatherCard() {
  return (
    <SurfaceCard className="justify-center">
      <WeatherCard />
    </SurfaceCard>
  )
}
