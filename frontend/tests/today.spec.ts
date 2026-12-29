import { expect, type Page, test } from "@playwright/test"
import {
  DESKTOP_VIEWPORTS,
  expectNoOverlap,
  expectNoPageScroll,
} from "./utils/one-screen"
import { createUser } from "./utils/privateApi"
import { randomEmail, randomPassword, randomTaskTitle } from "./utils/random"
import { logInUser } from "./utils/user"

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

// The title row is the date itself, with no greeting
// (docs/design/ui-review-decisions.md fix pass, "Today").
test("shows today's date as the page title, with no greeting", async ({
  page,
}) => {
  await page.clock.install({ time: new Date("2026-06-15T08:30:00") })
  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "Monday 15 June" }),
  ).toBeVisible()
  await expect(
    page.getByRole("heading", {
      name: /^Good (morning|afternoon|evening|night),/,
    }),
  ).toHaveCount(0)
})

test("Today's plan creates a task from quick-add text", async ({ page }) => {
  await page.goto("/")
  const title = randomTaskTitle()

  await expect(page.getByRole("button", { name: "Add task" })).toBeDisabled()

  await page.getByLabel("Quick add a task").fill(`${title} tomorrow 16:00`)
  await expect(page.getByText(`${title} · Tomorrow · 16:00`)).toBeVisible()

  await page.getByRole("button", { name: "Add task" }).click()
  await expect(page.getByText("Task created")).toBeVisible()
})

// Tasks and habits are per-owner, so a fresh user guarantees a clean slate
// — unlike approvals and notifications (no owner_id, shared across every
// test user), which a dedicated Today test can't isolate this way; those
// two cards' empty and populated states are only covered by the full
// suite staying green plus the react-reviewer round, not a new test here.
test.describe("hero, plan and habits cards", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
  })

  test("shows a factual empty state with nothing due and no habits", async ({
    page,
  }) => {
    await page.goto("/")
    await expect(
      page.getByText("Nothing due today, and no habits set up yet."),
    ).toBeVisible()
    await expect(page.getByText("Nothing due today.")).toBeVisible()
    await expect(page.getByText("Nothing needs you right now.")).toBeVisible()
  })

  test("shows today's progress once a task is due and a habit exists", async ({
    page,
  }) => {
    const title = randomTaskTitle()

    await page.goto("/plan")
    await page.getByLabel("Quick add a task").fill(`${title} today`)
    await page.getByLabel("Submit quick add").click()
    await expect(page.getByText("Task created")).toBeVisible()

    await page.goto("/health")
    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill("Drink water")
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Habit created successfully")).toBeVisible()

    await page.goto("/")
    await expect(page.getByText("0%")).toBeVisible()
    await expect(page.getByText("0 of 1 tasks · 0 of 1 habits")).toBeVisible()
    // The title appears twice (the hero's "next:" line and the plan
    // card's own row) — .first() just confirms it rendered at all.
    await expect(page.getByText(title).first()).toBeVisible()
    await expect(page.getByText("Drink water")).toBeVisible()
  })

  // Ticking is Today's one check-in point (docs/design/ui-review-decisions.md
  // "Today") — Health only creates/edits/deletes habits and shows a
  // read-only history, see tests/health.spec.ts.
  test("checks in a boolean habit from Today", async ({ page }) => {
    await page.goto("/health")
    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill("Meditate")
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Habit created successfully")).toBeVisible()

    await page.goto("/")
    const row = page.getByTestId("habit-row").filter({ hasText: "Meditate" })
    await row.getByRole("checkbox").click()
    await expect(row.getByRole("checkbox")).toHaveAttribute(
      "data-state",
      "checked",
    )
  })

  test("logs a numeric habit's value from Today", async ({ page }) => {
    await page.goto("/health")
    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill("Water")
    await page.getByLabel("Type").click()
    await page.getByRole("option", { name: "Numeric" }).click()
    await page.getByLabel("Target").fill("8")
    await page.getByLabel("Unit").fill("glasses")
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Habit created successfully")).toBeVisible()

    await page.goto("/")
    const input = page.getByLabel('Log glasses for "Water"')
    await input.fill("5")
    await input.blur()
    await expect(input).toHaveValue("5")
  })

  // Global "one screen" rule (docs/design/ui-review-decisions.md fix
  // pass, foundations): with real content in every card, the page must
  // still fit without scrolling or overlapping regions at desktop sizes.
  test("fits one screen with no scroll or overlap at desktop sizes", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    await page.goto("/plan")
    await page.getByLabel("Quick add a task").fill(`${title} today 09:00`)
    await page.getByLabel("Submit quick add").click()
    await expect(page.getByText("Task created")).toBeVisible()

    await page.goto("/health")
    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill("Stretch")
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Habit created successfully")).toBeVisible()

    for (const viewport of DESKTOP_VIEWPORTS) {
      await page.setViewportSize(viewport)
      await page.goto("/")
      await expect(page.getByText(title).first()).toBeVisible()

      await expectNoPageScroll(page)
      await expectNoOverlap(page, [
        page.getByTestId("today-region-hero"),
        page.getByTestId("today-region-weather"),
        page.getByTestId("today-region-plan"),
        page.getByTestId("today-region-habits"),
        page.getByTestId("today-region-needs-you"),
      ])

      if (viewport.name === "1440x900") {
        await page.screenshot({
          path: `test-results/today-${viewport.name}.png`,
        })
      }
    }
  })
})
