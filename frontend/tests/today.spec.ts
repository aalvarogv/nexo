import { expect, type Page, test } from "@playwright/test"

// A fixed, realistic MeteoSnapshot so these tests render the WeatherCard
// without ever calling the real Open-Meteo API (see ADR 0002).
const FIXTURE_FORECAST = {
  location: {
    name: "Madrid",
    country: "Spain",
    latitude: 40.4168,
    longitude: -3.7038,
    timezone: "Europe/Madrid",
  },
  current: {
    temperature_c: 18.4,
    apparent_temperature_c: 17.9,
    weather_code: 1,
  },
  days: [
    {
      date: "2026-06-15",
      temperature_min_c: 14.2,
      temperature_max_c: 24.5,
      apparent_temperature_min_c: 13.8,
      apparent_temperature_max_c: 23.9,
      precipitation_total_mm: 0,
      precipitation_probability_max_pct: 5,
      weather_code: 1,
      hourly: [],
    },
    {
      date: "2026-06-16",
      temperature_min_c: 15.0,
      temperature_max_c: 25.1,
      apparent_temperature_min_c: 14.6,
      apparent_temperature_max_c: 24.4,
      precipitation_total_mm: 0,
      precipitation_probability_max_pct: 10,
      weather_code: 2,
      hourly: [],
    },
    {
      date: "2026-06-17",
      temperature_min_c: 15.5,
      temperature_max_c: 23.8,
      apparent_temperature_min_c: 15.1,
      apparent_temperature_max_c: 23.0,
      precipitation_total_mm: 1.2,
      precipitation_probability_max_pct: 30,
      weather_code: 61,
      hourly: [],
    },
  ],
}

async function seedMeteoForecast(page: Page): Promise<void> {
  await page.request.post("/api/v1/private/agents/meteo/seed-run", {
    data: { output: FIXTURE_FORECAST },
  })
}

test.beforeEach(async ({ page }) => {
  await seedMeteoForecast(page)
})

test("shows a morning greeting and today's date", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-06-15T08:30:00") })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: /^Good morning,/ }),
  ).toBeVisible()
  await expect(page.getByText("Monday, June 15")).toBeVisible()
})

test("shows an afternoon greeting", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-06-15T14:00:00") })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: /^Good afternoon,/ }),
  ).toBeVisible()
})

test("shows an evening greeting", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-06-15T20:00:00") })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: /^Good evening,/ }),
  ).toBeVisible()
})

test("shows a night greeting", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-06-15T02:00:00") })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: /^Good night,/ }),
  ).toBeVisible()
})
