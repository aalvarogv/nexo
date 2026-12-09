import type { DailyForecast } from "@/client"
import { describeWeatherCode } from "./weatherCode"

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-xs font-medium uppercase text-muted-foreground">
        {label}
      </span>
      <span className="text-lg font-semibold">{value}</span>
    </div>
  )
}

export function WeatherDaySummary({ day }: { day: DailyForecast }) {
  const { icon: Icon, label } = describeWeatherCode(day.weather_code)

  return (
    <div className="flex flex-col gap-4 rounded-2xl bg-card p-4">
      <div className="flex items-center gap-3">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-domain-weather/20 text-domain-weather">
          <Icon className="size-5" />
        </div>
        <span className="text-base font-medium">{label}</span>
      </div>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat
          label="Temperature"
          value={`${Math.round(day.temperature_min_c)}° / ${Math.round(day.temperature_max_c)}°`}
        />
        <Stat
          label="Feels like"
          value={`${Math.round(day.apparent_temperature_min_c)}° / ${Math.round(day.apparent_temperature_max_c)}°`}
        />
        <Stat
          label="Rain chance"
          value={`${Math.round(day.precipitation_probability_max_pct)}%`}
        />
        <Stat
          label="Rain total"
          value={`${day.precipitation_total_mm.toFixed(1)} mm`}
        />
      </div>
    </div>
  )
}
