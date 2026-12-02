import { expect, test } from "@playwright/test"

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
