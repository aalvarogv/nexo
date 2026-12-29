import { Suspense } from "react"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { HourlyChart } from "./HourlyChart"
import { useMeteoForecast } from "./useMeteoForecast"
import { WeatherDaySummary } from "./WeatherDaySummary"

const DAY_TABS = ["Today", "Tomorrow", "Day after"] as const

function WeatherViewSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-32 w-full rounded-2xl" />
      <Skeleton className="h-56 w-full rounded-2xl" />
    </div>
  )
}

function WeatherViewContent() {
  const { data: forecast } = useMeteoForecast()

  if (!forecast) {
    return <WeatherViewSkeleton />
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold tracking-tight">
        {forecast.location.name}
      </h1>
      <Tabs defaultValue="0">
        <TabsList>
          {DAY_TABS.map((label, index) => (
            <TabsTrigger key={label} value={String(index)}>
              {label}
            </TabsTrigger>
          ))}
        </TabsList>
        {forecast.days.map((day, index) => (
          <TabsContent
            key={day.date}
            value={String(index)}
            className="flex flex-col gap-4"
          >
            <WeatherDaySummary day={day} />
            <HourlyChart hourly={day.hourly} />
          </TabsContent>
        ))}
      </Tabs>
      {forecast.provider === "met-norway" && (
        <p className="text-xs text-muted-foreground">
          Based on data from{" "}
          <a
            href="https://www.met.no/"
            target="_blank"
            rel="noreferrer"
            className="underline"
          >
            MET Norway
          </a>{" "}
          — Open-Meteo was briefly unavailable.
        </p>
      )}
    </div>
  )
}

export function WeatherView() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<WeatherViewSkeleton />}>
        <WeatherViewContent />
      </Suspense>
    </QueryErrorCard>
  )
}
