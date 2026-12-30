import { expect, test } from "@playwright/test"
import {
  DESKTOP_VIEWPORTS,
  expectNoOverlap,
  expectNoPageScroll,
} from "./utils/one-screen"
import { createUser } from "./utils/privateApi"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

function randomHabitName(): string {
  return `Habit ${Math.random().toString(36).slice(2, 10)}`
}

test("Health page is accessible and shows correct title", async ({ page }) => {
  await page.goto("/health")
  await expect(
    page.getByRole("heading", { name: "Health", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Sleep, movement, trends and habits — synced by Baymax"),
  ).toBeVisible()
})

test("fits one screen with no scroll or overlap at desktop sizes", async ({
  page,
}) => {
  await page.goto("/health")

  for (const viewport of DESKTOP_VIEWPORTS) {
    await page.setViewportSize(viewport)
    await expectNoPageScroll(page)
    await expectNoOverlap(page, [
      page.getByTestId("summary-row"),
      page.getByTestId("habit-history"),
    ])
  }

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.screenshot({ path: "test-results/health-1440x900.png" })
})

test.describe("Habits management", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
    await page.goto("/health")
  })

  // Ticking (boolean check-in and numeric value logging) moved to Today,
  // the habit's one check-in point — see tests/today.spec.ts. Health keeps
  // only creation, a read-only history and management (edit/delete) below.

  test("Create a boolean habit, shown with its completion history", async ({
    page,
  }) => {
    const name = randomHabitName()

    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill(name)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Habit created successfully")).toBeVisible()
    const row = page.getByTestId("habit-row").filter({ hasText: name })
    await expect(row.getByText("0%")).toBeVisible()
    await expect(row.getByRole("checkbox")).toHaveCount(0)
  })

  test("Numeric habit requires a target and unit", async ({ page }) => {
    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill(randomHabitName())
    await page.getByLabel("Type").click()
    await page.getByRole("option", { name: "Numeric" }).click()
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Target is required")).toBeVisible()
    await expect(page.getByText("Unit is required")).toBeVisible()
  })

  test.describe("Edit and delete", () => {
    let habitName: string

    test.beforeEach(async ({ page }) => {
      habitName = randomHabitName()

      await page.getByRole("button", { name: "Add habit" }).click()
      await page.getByLabel("Name").fill(habitName)
      await page.getByRole("button", { name: "Save" }).click()
      await expect(page.getByText("Habit created successfully")).toBeVisible()
      await expect(page.getByRole("dialog")).not.toBeVisible()
    })

    test("Edit a habit successfully", async ({ page }) => {
      const row = page.getByTestId("habit-row").filter({ hasText: habitName })
      await row.getByRole("button").last().click()
      await page.getByRole("menuitem", { name: "Edit Habit" }).click()

      const updatedName = randomHabitName()
      await page.getByLabel("Name").fill(updatedName)
      await page.getByRole("button", { name: "Save" }).click()

      await expect(page.getByText("Habit updated successfully")).toBeVisible()
      await expect(page.getByText(updatedName)).toBeVisible()
    })

    test("Delete a habit successfully", async ({ page }) => {
      const row = page.getByTestId("habit-row").filter({ hasText: habitName })
      await row.getByRole("button").last().click()
      await page.getByRole("menuitem", { name: "Delete Habit" }).click()

      await page.getByRole("button", { name: "Delete" }).click()

      await expect(
        page.getByText("The habit was deleted successfully"),
      ).toBeVisible()
      await expect(page.getByText(habitName)).not.toBeVisible()
    })
  })
})

test.describe("Habits empty state", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Shows empty state message when no habits exist", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createUser({ email, password })
    await logInUser(page, email, password)

    await page.goto("/health")

    await expect(page.getByText("You don't have any habits yet")).toBeVisible()
    await expect(
      page.getByText("Add one to start tracking its 28-day history"),
    ).toBeVisible()
  })
})
