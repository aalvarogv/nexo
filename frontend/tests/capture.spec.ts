import { expect, test } from "@playwright/test"

// iPhone-width viewport (see docs/design/ui-guidelines.md §1, mobile first).
const MOBILE_VIEWPORT = { width: 390, height: 844 }

test.describe("mobile capture", () => {
  test.use({ viewport: MOBILE_VIEWPORT })

  test("the floating + button above the bottom bar opens capture", async ({
    page,
  }) => {
    await page.goto("/")

    const fab = page.getByRole("button", { name: "Capture" })
    await expect(fab).toBeVisible()

    await fab.click()

    // Today's own inline Capture card renders behind the dialog, with the
    // same placeholder — scope to the dialog so the two don't collide.
    const dialog = page.getByRole("dialog")
    await expect(dialog.getByRole("heading", { name: "Capture" })).toBeVisible()
    await expect(dialog.getByPlaceholder("dentist Tue 16:00")).toBeVisible()
  })
})

test("the floating capture button is mobile-only", async ({ page }) => {
  await page.goto("/")

  await expect(page.getByRole("button", { name: "Capture" })).toHaveCount(0)
})
