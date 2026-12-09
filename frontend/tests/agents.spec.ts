import { expect, type Page, test } from "@playwright/test"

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

// A unique title per call: the dev database isn't reset between e2e runs
// (see CLAUDE.md "Deferred: e2e test isolation"), so a fixed title would
// match leftover notifications from earlier runs too.
function seedMeteoNotification(page: Page): Promise<{ title: string }> {
  const title = `Meteo needs attention ${crypto.randomUUID()}`
  return page.request
    .post("/api/v1/private/agents/meteo/seed-notification", {
      data: { title, body: "The forecast run failed." },
    })
    .then(() => ({ title }))
}

test("shows Meteo under Environment on the Agents overview page", async ({
  page,
}) => {
  await seedMeteoRun(page)

  await page.goto("/agents")
  await expect(page.getByRole("heading", { name: "Environment" })).toBeVisible()
  await expect(page.getByRole("link", { name: /Meteo/ })).toBeVisible()
})

test("opens an agent's detail page and shows its run history", async ({
  page,
}) => {
  const { run_id } = await seedMeteoRun(page)

  await page.goto("/agents")
  await page.getByRole("link", { name: /Meteo/ }).click()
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

  test("bottom tab bar opens the Agents section", async ({ page }) => {
    await seedMeteoRun(page)

    await page.goto("/")
    await page.getByRole("link", { name: "Agents" }).click()
    await expect(page).toHaveURL("/agents")
  })

  test("More opens the sidebar sheet", async ({ page }) => {
    await page.goto("/")
    await page.getByRole("button", { name: "More" }).click()
    await expect(page.getByRole("link", { name: "Admin" })).toBeVisible()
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
