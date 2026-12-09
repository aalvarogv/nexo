import { createFileRoute } from "@tanstack/react-router"

import { WeatherView } from "@/components/Weather/WeatherView"

export const Route = createFileRoute("/_layout/weather")({
  component: WeatherView,
  head: () => ({
    meta: [
      {
        title: "Weather - Nexo",
      },
    ],
  }),
})
