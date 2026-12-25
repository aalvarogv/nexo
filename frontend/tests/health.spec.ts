import { expect, test } from "@playwright/test"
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
    page.getByText("Habits, and Apple Health data synced by Baymax"),
  ).toBeVisible()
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

  test("Create a boolean habit and check it in", async ({ page }) => {
    const name = randomHabitName()

    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill(name)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Habit created successfully")).toBeVisible()
    const row = page.getByTestId("habit-row").filter({ hasText: name })
    await row.getByRole("checkbox").click()

    await expect(row.getByRole("checkbox")).toHaveAttribute(
      "data-state",
      "checked",
    )
  })

  test("Create a numeric habit and log a value", async ({ page }) => {
    const name = randomHabitName()

    await page.getByRole("button", { name: "Add habit" }).click()
    await page.getByLabel("Name").fill(name)
    await page.getByLabel("Type").click()
    await page.getByRole("option", { name: "Numeric" }).click()
    await page.getByLabel("Target").fill("8000")
    await page.getByLabel("Unit").fill("steps")
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Habit created successfully")).toBeVisible()
    const row = page.getByTestId("habit-row").filter({ hasText: name })
    await row.getByRole("spinbutton").fill("9000")
    await row.getByRole("spinbutton").blur()

    await expect(row.getByText("/ 8000 steps")).toBeVisible()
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
      page.getByText("Add a habit to start tracking it"),
    ).toBeVisible()
  })
})
