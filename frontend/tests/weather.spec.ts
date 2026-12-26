import { expect, type Page, test } from "@playwright/test"

// iPhone-width viewport (see docs/design/ui-guidelines.md §1, mobile first).
const MOBILE_VIEWPORT = { width: 390, height: 844 }

function hourly(date: string) {
  return Array.from({ length: 24 }, (_, hour) => ({
    time: `${date}T${String(hour).padStart(2, "0")}:00:00`,
    temperature_c: 15 + Math.sin(hour / 4) * 8,
    apparent_temperature_c: 14 + Math.sin(hour / 4) * 8,
    precipitation_probability_pct: hour >= 16 && hour <= 20 ? 40 : 5,
    precipitation_mm: hour >= 16 && hour <= 20 ? 0.6 : 0,
    weather_code: 1,
  }))
}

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
      hourly: hourly("2026-06-15"),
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
      hourly: hourly("2026-06-16"),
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
      hourly: hourly("2026-06-17"),
    },
  ],
}

async function seedMeteoForecast(page: Page): Promise<void> {
  await page.request.post("/api/v1/private/agents/meteo/seed-run", {
    data: { output: FIXTURE_FORECAST },
  })
}

test.use({ viewport: MOBILE_VIEWPORT })

test.beforeEach(async ({ page }) => {
  await seedMeteoForecast(page)
  await page.clock.install({ time: new Date("2026-06-15T08:30:00") })
})

test("opens the weather view from the WeatherCard", async ({ page }) => {
  await page.goto("/")
  await page.getByRole("link", { name: /Madrid, today/ }).click()
  await expect(page).toHaveURL("/weather")
  await expect(page.getByRole("heading", { name: "Madrid" })).toBeVisible()
})

test("switches days with the Today · Tomorrow · Day after tabs", async ({
  page,
}) => {
  await page.goto("/weather")
  await expect(page.getByText("14° / 25°")).toBeVisible()

  await page.getByRole("tab", { name: "Day after" }).click()
  await expect(page.getByText("16° / 24°")).toBeVisible()
  await expect(page.getByText("1.2 mm")).toBeVisible()
})

test("renders the hourly chart with a legend and axis units", async ({
  page,
}) => {
  await page.goto("/weather")
  await expect(page.locator(".recharts-surface").first()).toBeVisible()
  await expect(page.getByText("Temperature (°C)")).toBeVisible()
  await expect(page.getByText("Rain probability (%)")).toBeVisible()
})

// Before Meteo's first successful run, readMeteoForecast() 404s. WeatherCard
// and WeatherView share one hook (useMeteoForecast) for this, so both must
// show the loading state they poll through, never the generic error card.
test.describe("before Meteo's first successful run", () => {
  async function mockNoForecastYet(page: Page): Promise<void> {
    await page.route("**/api/v1/agents/meteo/forecast", async (route) => {
      await route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ detail: "No forecast available yet" }),
      })
    })
  }

  test("shows the loading state, not the generic error, when visiting /weather directly", async ({
    page,
  }) => {
    await mockNoForecastYet(page)
    await page.goto("/weather")
    await expect(page.locator('[data-slot="skeleton"]').first()).toBeVisible()
    await expect(page.getByText("Couldn't load this")).not.toBeVisible()
  })

  test("keeps the loading state, not a crash, when navigating there from the WeatherCard", async ({
    page,
  }) => {
    await mockNoForecastYet(page)
    await page.goto("/")
    await page.getByRole("link", { name: "Weather" }).click()
    await expect(page).toHaveURL("/weather")
    await expect(page.locator('[data-slot="skeleton"]').first()).toBeVisible()
    await expect(page.getByText("Couldn't load this")).not.toBeVisible()
  })
})

// ADR 0019: when Open-Meteo was rate-limited and the run fell back to MET
// Norway, its own attribution must show wherever the data appears. Mocked
// via `page.route` rather than the shared seed-run endpoint: Meteo's "latest
// run" is one global row, and `fullyParallel` means another test seeding its
// own (provider-less) fixture could otherwise overwrite this one mid-test.
test("shows the MET Norway attribution when the forecast came from the fallback", async ({
  page,
}) => {
  await page.route("**/api/v1/agents/meteo/forecast", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...FIXTURE_FORECAST,
        provider: "met-norway",
        finished_at: new Date().toISOString(),
        is_stale: false,
        is_running: false,
      }),
    })
  })
  await page.goto("/weather")
  await expect(page.getByText("Based on data from")).toBeVisible()
  await expect(page.getByRole("link", { name: "MET Norway" })).toBeVisible()
})

test("shows no attribution for an ordinary Open-Meteo forecast", async ({
  page,
}) => {
  await page.route("**/api/v1/agents/meteo/forecast", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...FIXTURE_FORECAST,
        provider: "open-meteo",
        finished_at: new Date().toISOString(),
        is_stale: false,
        is_running: false,
      }),
    })
  })
  await page.goto("/weather")
  await expect(page.getByText("Based on data from")).not.toBeVisible()
})
