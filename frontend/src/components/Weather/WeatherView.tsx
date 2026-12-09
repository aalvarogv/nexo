import { useSuspenseQuery } from "@tanstack/react-query"
import { Suspense } from "react"
import type { MeteoForecastPublic } from "@/client"
import { AgentsService } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { HourlyChart } from "./HourlyChart"
import { WeatherDaySummary } from "./WeatherDaySummary"

const DAY_TABS = ["Today", "Tomorrow", "Day after"] as const

async function fetchForecast(): Promise<MeteoForecastPublic> {
  return (await AgentsService.readMeteoForecast()).data
}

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
  const { data: forecast } = useSuspenseQuery({
    queryFn: fetchForecast,
    queryKey: ["meteo-forecast"],
  })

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
