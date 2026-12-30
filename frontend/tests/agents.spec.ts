import { expect, type Page, test } from "@playwright/test"

import {
  DESKTOP_VIEWPORTS,
  expectNoOverlap,
  expectNoPageScroll,
} from "./utils/one-screen"

async function seedMeteoRun(page: Page): Promise<{ run_id: string }> {
  const response = await page.request.post(
    "/api/v1/private/agents/meteo/seed-run",
    {
      data: {
        trigger: "manual",
        status: "succeeded",
        steps: [
          { name: "Fetch forecast", status: "succeeded" },
          { name: "Store forecast snapshot", status: "succeeded" },
        ],
        proposed_actions: [
          {
            action_type: "fetch_forecast",
            autonomy_level: 0,
            decision: "informed",
          },
          {
            action_type: "store_forecast_snapshot",
            autonomy_level: 1,
            decision: "executed",
          },
        ],
      },
    },
  )
  return response.json()
}

// A unique title per call: tests run in parallel against the same
// database, so a fixed title would match other tests' notifications too.
function seedMeteoNotification(page: Page): Promise<{ title: string }> {
  const title = `Meteo needs attention ${crypto.randomUUID()}`
  return page.request
    .post("/api/v1/private/agents/meteo/seed-notification", {
      data: { title, body: "The forecast run failed." },
    })
    .then(() => ({ title }))
}

test("shows Meteo with its department on the Agents control room", async ({
  page,
}) => {
  await seedMeteoRun(page)

  await page.goto("/agents")
  const meteoRow = page.getByTestId("agent-row").filter({ hasText: "Meteo" })
  await expect(meteoRow).toBeVisible()
  await expect(meteoRow.getByText("Environment")).toBeVisible()
})

test("opens an agent's detail page and shows its run history", async ({
  page,
}) => {
  const { run_id } = await seedMeteoRun(page)

  await page.goto("/agents")
  await page.getByTestId("agent-row").filter({ hasText: "Meteo" }).click()
  await expect(page).toHaveURL(/\/agents\/.+/)
  await expect(page.getByRole("heading", { name: "Meteo" })).toBeVisible()

  // Other tests seed runs for the same shared Meteo agent concurrently, so
  // select this test's own run explicitly rather than assuming it's the
  // most recent one in the list.
  await page.locator(`[data-run-id="${run_id}"]`).click()
  await expect(page.getByText("Fetch forecast")).toBeVisible()
  await expect(page.getByText("Store forecast snapshot")).toBeVisible()
  await expect(page.getByText("fetch_forecast", { exact: true })).toBeVisible()
})

test("Today's timeline aligns a just-finished run's bar with the now-line", async ({
  page,
}) => {
  const { run_id } = await seedMeteoRun(page)

  await page.goto("/agents")
  // Seeded with no custom started_at/finished_at — both default to "now"
  // on the backend, so this run's bar should sit right under the now-line.
  const bar = page.locator(`[data-run-id="${run_id}"]`)
  const nowLine = page.getByTestId("timeline-now-line")
  // A generous timeout: under full-suite parallel load the backend can be
  // slow enough that the default 5s isn't always enough for this run to
  // show up.
  await expect(bar).toBeVisible({ timeout: 15000 })
  await expect(nowLine).toBeVisible()

  const [barBox, lineBox] = await Promise.all([
    bar.boundingBox(),
    nowLine.boundingBox(),
  ])
  if (!barBox || !lineBox) throw new Error("missing bounding box")
  const barCenter = barBox.x + barBox.width / 2
  // Generous tolerance for the bar's own ~10px minimum width and a slow
  // request landing a few minutes after the seed call — the bug this
  // guards against drifted by tens of pixels, growing with the time of
  // day, which this would still catch.
  expect(Math.abs(barCenter - lineBox.x)).toBeLessThan(20)
})

test("notification bell shows an unread notification and clears it on click", async ({
  page,
}) => {
  const { title } = await seedMeteoNotification(page)

  await page.goto("/")
  await page.getByRole("button", { name: "Notifications" }).click()
  const item = page.getByRole("menuitem").filter({ hasText: title })
  await expect(item).toBeVisible()
  await expect(item.getByTestId("unread-dot")).toBeVisible()

  await item.click()
  await expect(item.getByTestId("unread-dot")).toHaveCount(0)
})

test.describe("mobile navigation", () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test("the header's Agents icon opens the Agents section", async ({
    page,
  }) => {
    await seedMeteoRun(page)

    await page.goto("/")
    await page.getByRole("link", { name: "Agents" }).click()
    await expect(page).toHaveURL("/agents")
  })

  test("the user menu opens and shows Admin", async ({ page }) => {
    await page.goto("/")
    await page.getByTestId("user-menu").click()
    await expect(page.getByRole("menuitem", { name: "Admin" })).toBeVisible()
  })
})

test.describe("agent stats page", () => {
  test("shows every agent's stats and links to it from the overview", async ({
    page,
  }) => {
    await page.goto("/agents")
    await page.getByRole("link", { name: "View stats" }).click()
    await expect(page).toHaveURL("/agents/stats")
    await expect(
      page.getByRole("heading", { name: "Agent stats" }),
    ).toBeVisible()

    await expect(page.getByRole("row", { name: /Meteo/ })).toBeVisible()
    await expect(page.getByRole("row", { name: /Centinela/ })).toBeVisible()
  })

  test("filtering by department narrows the table", async ({ page }) => {
    await page.goto("/agents/stats")
    await expect(page.getByRole("row", { name: /Meteo/ })).toBeVisible()

    await page.getByRole("combobox").click()
    await page.getByRole("option", { name: "System" }).click()

    await expect(page.getByRole("row", { name: /Centinela/ })).toBeVisible()
    await expect(page.getByRole("row", { name: /Meteo/ })).toHaveCount(0)
  })

  test("switching to the 30 day tab keeps the table visible", async ({
    page,
  }) => {
    await page.goto("/agents/stats")
    await page.getByRole("tab", { name: "30 days" }).click()
    await expect(page.getByRole("row", { name: /Centinela/ })).toBeVisible()
  })
})

test.describe("one-screen layout", () => {
  for (const view of ["dashboard", "room"] as const) {
    test(`fits one screen with no scroll or overlap at desktop sizes (${view})`, async ({
      page,
    }) => {
      await seedMeteoRun(page)
      await page.goto(`/agents?view=${view}`)

      for (const viewport of DESKTOP_VIEWPORTS) {
        await page.setViewportSize(viewport)
        await expectNoPageScroll(page)
        await expectNoOverlap(
          page,
          view === "room"
            ? [page.getByRole("heading", { name: "Agents" })]
            : [
                page.getByTestId("control-room-hero"),
                page.getByTestId("todays-timeline"),
                page.getByTestId("agents-list"),
                page.getByTestId("agents-sidebar"),
              ],
        )
      }

      await page.setViewportSize({ width: 1440, height: 900 })
      await page.screenshot({
        path: `test-results/agents-${view}-1440x900.png`,
      })
    })
  }
})
