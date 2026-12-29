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

async function openPat(page: Page): Promise<void> {
  await page.goto("/agents")
  await page.getByRole("link", { name: /^Pat\b/ }).click()
  await expect(page.getByRole("heading", { name: "Pat" })).toBeVisible()
}

test("shows Pat's classified mail with category and review badges", async ({
  page,
}) => {
  const jobs = await seedMail(page, {
    category: "jobs",
    summary: "Interview invitation for a data role",
    dates: [{ date: "2027-01-20", kind: "event", label: "Call on 2027-01-20" }],
    tasks: ["Confirm your availability"],
  })
  const unsure = await seedMail(page, {
    category: "other",
    summary: "Vague follow-up",
    confidence: 0.4,
    llm_status: "failed",
  })

  await openPat(page)
  // Filtered, so other tests' rows can't push these off the first page.
  await page.getByRole("button", { name: "jobs", exact: true }).click()

  const jobsRow = page.getByTestId("mail-row").filter({ hasText: jobs })
  await expect(jobsRow.getByText("jobs", { exact: true })).toBeVisible()
  await expect(jobsRow.getByText("2027-01-20")).toBeVisible()
  await expect(jobsRow.getByText("Confirm your availability")).toBeVisible()
  await page.getByRole("button", { name: "other", exact: true }).click()
  const unsureRow = page.getByTestId("mail-row").filter({ hasText: unsure })
  await expect(
    unsureRow.getByText("Low confidence · model failed"),
  ).toBeVisible()
})

test("shows the mail's subject above its summary", async ({ page }) => {
  const subject = `Chapter 2 ${crypto.randomUUID().slice(0, 8)}`
  const summary = await seedMail(page, {
    category: "important",
    subject,
    summary: "Asks for the updated figures",
  })

  await openPat(page)
  await page.getByRole("button", { name: "important", exact: true }).click()

  const row = page.getByTestId("mail-row").filter({ hasText: summary })
  await expect(row.getByText(subject)).toBeVisible()
})

test("saves important senders, who always classify as important", async ({
  page,
}) => {
  const sender = `vip-${crypto.randomUUID().slice(0, 8)}@example.com`

  await openPat(page)
  const input = page.getByLabel("Important senders")
  await input.fill(sender)
  const saved = page.waitForResponse(
    (r) => /\/agents\/[^/]+$/.test(r.url()) && r.request().method() === "PATCH",
  )
  await page.getByRole("button", { name: "Save" }).click()
  expect((await saved).ok()).toBeTruthy()
  await expect(page.getByText("Important senders saved")).toBeVisible()

  await page.reload()
  await expect(page.getByLabel("Important senders")).toHaveValue(sender)
})

test("filters Pat's mail by category", async ({ page }) => {
  const travel = await seedMail(page, {
    category: "travel",
    summary: "Train booking confirmed",
  })
  const promo = await seedMail(page, {
    category: "promotions",
    summary: "Weekend sale",
  })

  await openPat(page)
  await page.getByRole("button", { name: "travel", exact: true }).click()

  await expect(
    page.getByRole("button", { name: "travel", exact: true }),
  ).toHaveAttribute("aria-pressed", "true")
  await expect(page.getByText(travel)).toBeVisible()
  await expect(page.getByText(promo)).toHaveCount(0)
})

test("holds mail routed to an agent that isn't built yet, never implying it was delivered", async ({
  page,
}) => {
  const scheduling = await seedMail(page, {
    category: "scheduling",
    summary: "Move Thursday's meeting",
    routed_to: "casio",
  })

  await openPat(page)
  await page.getByRole("button", { name: "scheduling", exact: true }).click()

  const row = page.getByTestId("mail-row").filter({ hasText: scheduling })
  await expect(row.getByText("Held for Casio (not built yet)")).toBeVisible()
})

test("adding an extracted task to Plan creates a real task there", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "jobs",
    summary: "Please confirm the interview slot",
    tasks: [`Confirm the slot ${crypto.randomUUID().slice(0, 8)}`],
  })

  await openPat(page)
  await page.getByRole("button", { name: "jobs", exact: true }).click()
  const row = page.getByTestId("mail-row").filter({ hasText: summary })
  const taskText = `test-e2e task ${crypto.randomUUID().slice(0, 8)}`

  await row.getByRole("button", { name: "Add to Plan", exact: true }).click()
  const titleInput = row.getByLabel(/Task title/)
  await titleInput.fill(taskText)
  const created = page.waitForResponse(
    (r) => r.url().includes("/items/tasks/") && r.request().method() === "POST",
  )
  await row.getByRole("button", { name: "Confirm", exact: true }).click()
  expect((await created).ok()).toBeTruthy()
  // No date was extracted for this item, so the task has none either — the
  // link back to it still shows (docs/design/ui-guidelines.md's Plan
  // section, "Email ↔ task link, both ways").
  await expect(row.getByRole("link", { name: "Task · no date" })).toBeVisible()

  await page.goto("/plan?view=list")
  await expect(
    page.getByTestId("task-group").getByTestId("task-row").filter({
      hasText: taskText,
    }),
  ).toBeVisible()
})

test("dismissing an extracted date needs no confirm step", async ({ page }) => {
  const summary = await seedMail(page, {
    category: "important",
    summary: "Renewal notice",
    dates: [
      { date: "2027-03-01", kind: "deadline", label: "Renew by 2027-03-01" },
    ],
  })

  await openPat(page)
  await page.getByRole("button", { name: "important", exact: true }).click()
  const row = page.getByTestId("mail-row").filter({ hasText: summary })

  const dismissed = page.waitForResponse(
    (r) => r.url().includes("/items/dates/") && r.request().method() === "POST",
  )
  await row.getByRole("button", { name: "Dismiss", exact: true }).click()
  expect((await dismissed).ok()).toBeTruthy()
  await expect(row.getByText("Dismissed")).toBeVisible()
})

test("a pending draft links to the inbox, and approving it saves it", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "important",
    summary: "Asks for the updated figures",
    draft: "Hi, I'll send them tomorrow.",
  })

  await openPat(page)
  await page.getByRole("button", { name: "important", exact: true }).click()
  const row = page.getByTestId("mail-row").filter({ hasText: summary })
  await row.getByRole("link", { name: /Draft waiting for approval/ }).click()

  await expect(page).toHaveURL(/\/agents\/approvals/)
  const highlighted = page.locator('[aria-current="true"]')
  await expect(highlighted.getByText(/Draft a reply to/)).toBeVisible()
  const decided = page.waitForResponse(
    (r) => r.url().includes("/decision") && r.request().method() === "POST",
  )
  await highlighted.getByRole("button", { name: "Approve" }).click()
  expect((await decided).ok()).toBeTruthy()

  await openPat(page)
  await page.getByRole("button", { name: "important", exact: true }).click()
  await expect(
    page
      .getByTestId("mail-row")
      .filter({ hasText: summary })
      .getByText("Draft saved in Gmail"),
  ).toBeVisible()
})
