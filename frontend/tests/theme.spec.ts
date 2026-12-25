import { expect, test } from "@playwright/test"

test("a dark/system preference stored before the toggle was hidden is ignored and cleared", async ({
  page,
}) => {
  await page.goto("/")
  await page.evaluate(() => localStorage.setItem("vite-ui-theme", "dark"))

  await page.reload()

  await expect(page.locator("html")).toHaveClass(/light/)
  await expect(page.locator("html")).not.toHaveClass(/dark/)
  const stored = await page.evaluate(() =>
    localStorage.getItem("vite-ui-theme"),
  )
  expect(stored).toBeNull()
})
