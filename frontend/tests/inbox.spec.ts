import { expect, type Page, test } from "@playwright/test"

// Unique text per call: tests run in parallel against one database.
async function seedMail(
  page: Page,
  data: Record<string, unknown>,
): Promise<string> {
  const summary = `${data.summary} ${crypto.randomUUID().slice(0, 8)}`
  const response = await page.request.post(
    "/api/v1/private/agents/pat/seed-mail",
    { data: { ...data, summary } },
  )
  expect(response.ok()).toBeTruthy()
  return summary
}

test("selecting a mail shows its extracted items as actionable, never dead buttons", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "jobs",
    summary: "Interview invitation",
    dates: [{ date: "2027-01-20", kind: "event", label: "Call on 2027-01-20" }],
    tasks: ["Confirm your availability"],
  })

  await page.goto("/inbox")
  await page.getByTestId("mail-row").filter({ hasText: summary }).click()

  await expect(page.getByText("Confirm your availability")).toBeVisible()
  await expect(page.getByText(/Event ·/)).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Add to Plan", exact: true }).first(),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Dismiss", exact: true }).first(),
  ).toBeVisible()
})

test("adding an extracted date to Plan opens a confirm step, then links to the task", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "admin",
    summary: "Renewal notice",
    dates: [
      { date: "2027-03-01", kind: "deadline", label: "Renew by 2027-03-01" },
    ],
  })

  await page.goto("/inbox")
  await page.getByTestId("mail-row").filter({ hasText: summary }).click()

  await page.getByRole("button", { name: "Add to Plan", exact: true }).click()
  const titleInput = page.getByLabel(/Task title/)
  await expect(titleInput).toHaveValue("Renew by 2027-03-01")
  const dateInput = page.getByLabel(/Due date/)
  await expect(dateInput).toHaveValue("2027-03-01")

  const created = page.waitForResponse(
    (r) => r.url().includes("/items/dates/") && r.request().method() === "POST",
  )
  await page.getByRole("button", { name: "Confirm", exact: true }).click()
  expect((await created).ok()).toBeTruthy()
  // The source email now shows its linked task's own due date, as a link
  // back to it (docs/design/ui-guidelines.md's Plan section, "Email ↔ task
  // link, both ways"), not just a static "Added to Plan" label.
  await expect(
    page.getByTestId("mail-preview").getByRole("link", { name: /^Task ·/ }),
  ).toBeVisible()
})

test("holds mail routed to an agent that isn't built yet, in both the hero and the mail detail", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "scheduling",
    summary: "Move Thursday's meeting",
    routed_to: "casio",
  })

  await page.goto("/inbox")
  // Other parallel tests route mail to Casio too: the hero's own count is
  // shared state, so only its wording (never "N to Casio") is checked here.
  await expect(
    page.getByText(/held for Casio \(not built yet\)/i).first(),
  ).toBeVisible()

  await page.getByTestId("mail-row").filter({ hasText: summary }).click()
  await expect(
    page
      .getByTestId("mail-preview")
      .getByText("Held for Casio (not built yet)"),
  ).toBeVisible()
})
