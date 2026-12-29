import { expect, type Page, test } from "@playwright/test"

async function seedOverdueApplication(
  page: Page,
  data: { company: string; role: string; applied_days_ago: number },
): Promise<void> {
  const response = await page.request.post(
    "/api/v1/private/agents/florentino/seed-application",
    { data: { status: "applied", ...data } },
  )
  expect(response.ok()).toBeTruthy()
}

test("shows the check-in card on Work and saves an answer", async ({
  page,
}) => {
  await page.goto("/work")
  await expect(
    page.getByRole("heading", { name: "Check-in with Mourinho" }),
  ).toBeVisible()

  // The question text varies by day; target the form's own textarea by its
  // aria-labelledby relationship instead of a fixed question string.
  const answerBox = page.locator("textarea[aria-labelledby='checkin-question']")
  await answerBox.fill("Shipped the Work redesign today.")
  await page.getByRole("button", { name: "Save answer" }).click()
  await expect(page.getByText("Answer saved")).toBeVisible()
})

test("flags an application overdue for a reply and lets you follow up", async ({
  page,
}) => {
  const tag = crypto.randomUUID().slice(0, 8)
  const company = `Overdue Co ${tag}`
  await seedOverdueApplication(page, {
    company,
    role: "Data Analyst",
    applied_days_ago: 8,
  })

  await page.goto("/work")
  const row = page.getByTestId("application-row").filter({ hasText: company })
  await expect(row).toBeVisible()
  await expect(page.getByText("No reply for over a week")).toBeVisible()

  await page.getByRole("button", { name: "Follow up" }).first().click()
  await expect(page.getByText("Added a follow-up task to Plan")).toBeVisible()
})
