import { expect, test } from "@playwright/test"

test("the desktop nav links to the Training placeholder page", async ({
  page,
}) => {
  await page.goto("/")
  await page.getByRole("link", { name: "Training" }).click()
  await expect(page).toHaveURL("/training")
  await expect(
    page.getByText("Coming soon: your training calendar"),
  ).toBeVisible()
})

test.describe("mobile navigation", () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test("the header's Training icon opens the Training page, and it has no bottom-bar slot", async ({
    page,
  }) => {
    await page.goto("/")
    const bottomBar = page.getByRole("navigation", { name: "Sections" })
    await expect(bottomBar.getByText("Training")).toHaveCount(0)

    await page.getByRole("link", { name: "Training" }).click()
    await expect(page).toHaveURL("/training")
  })
})
