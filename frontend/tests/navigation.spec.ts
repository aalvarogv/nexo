import { expect, test } from "@playwright/test"

test("old /tasks URL redirects permanently to /plan", async ({ page }) => {
  await page.goto("/tasks")
  await expect(page).toHaveURL("/plan")
})

test("old /habits URL redirects permanently to /health", async ({ page }) => {
  await page.goto("/habits")
  await expect(page).toHaveURL("/health")
})

test("old /applications URL redirects permanently to /work", async ({
  page,
}) => {
  await page.goto("/applications")
  await expect(page).toHaveURL("/work")
})

test("old /applications/$id URL redirects permanently to /work/$id", async ({
  page,
}) => {
  await page.goto("/applications/00000000-0000-0000-0000-000000000000")
  await expect(page).toHaveURL("/work/00000000-0000-0000-0000-000000000000")
})
