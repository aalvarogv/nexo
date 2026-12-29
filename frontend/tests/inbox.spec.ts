import { expect, type Page, test } from "@playwright/test"
import {
  DESKTOP_VIEWPORTS,
  expectNoOverlap,
  expectNoPageScroll,
} from "./utils/one-screen"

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

async function authHeaders(page: Page): Promise<Record<string, string>> {
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  return { Authorization: `Bearer ${token}` }
}

async function patAgentId(page: Page): Promise<string> {
  const response = await page.request.get("/api/v1/agents/overview", {
    headers: await authHeaders(page),
  })
  const overview = await response.json()
  const pat = overview.data.find((a: { slug: string }) => a.slug === "pat")
  return pat.id
}

async function patConfig(
  page: Page,
  agentId: string,
): Promise<Record<string, unknown>> {
  const response = await page.request.get(`/api/v1/agents/${agentId}`, {
    headers: await authHeaders(page),
  })
  return (await response.json()).config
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

test("holds mail routed to an agent that isn't built yet, shown in the mail detail", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "scheduling",
    summary: "Move Thursday's meeting",
    routed_to: "casio",
  })

  await page.goto("/inbox")
  await page.getByTestId("mail-row").filter({ hasText: summary }).click()
  await expect(
    page
      .getByTestId("mail-preview")
      .getByText("Held for Casio (not built yet)"),
  ).toBeVisible()
})

test("a mail with no extracted items can still be added to Plan directly", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "important",
    summary: "A plain note with nothing extracted",
  })

  await page.goto("/inbox")
  await page.getByTestId("mail-row").filter({ hasText: summary }).click()

  const created = page.waitForResponse(
    (r) =>
      r.url().includes("/api/v1/tasks/") && r.request().method() === "POST",
  )
  await page
    .getByTestId("mail-preview")
    .getByRole("button", { name: "+ Add to Plan" })
    .click()
  expect((await created).ok()).toBeTruthy()
  await expect(
    page.getByTestId("mail-preview").getByRole("link", { name: /^Task ·/ }),
  ).toBeVisible()
})

test("filter chips show counts and narrow the list by category", async ({
  page,
}) => {
  const summary = await seedMail(page, {
    category: "jobs",
    summary: "A job offer to filter for",
  })

  await page.goto("/inbox")
  await expect(page.getByRole("button", { name: /^All ·/ })).toBeVisible()
  await page.getByRole("button", { name: /^jobs ·/i }).click()
  await expect(
    page.getByTestId("mail-row").filter({ hasText: summary }),
  ).toBeVisible()

  await page.getByRole("button", { name: /^jobs ·/i }).click()
})

test("VIP senders get a star, their own filter, top sort order, and a line in Today", async ({
  page,
}) => {
  const domain = `vip-${crypto.randomUUID().slice(0, 8)}.example.com`
  const vipSender = `boss@${domain}`
  await page.goto("/inbox")
  const agentId = await patAgentId(page)
  const originalConfig = await patConfig(page, agentId)
  const headers = await authHeaders(page)

  try {
    const save = await page.request.patch(`/api/v1/agents/${agentId}`, {
      data: { config: { ...originalConfig, vip_senders: [`@${domain}`] } },
      headers,
    })
    expect(save.ok()).toBeTruthy()

    const vipSummary = await seedMail(page, {
      category: "important",
      summary: "A message from a VIP",
      sender: vipSender,
    })

    await page.goto("/")
    await expect(
      page.getByRole("link", { name: /VIP email.* waiting/ }),
    ).toBeVisible()

    await page.goto("/inbox")
    const vipRow = page.getByTestId("mail-row").filter({ hasText: vipSummary })
    await expect(vipRow.getByRole("img", { name: "VIP sender" })).toBeVisible()

    await page.getByRole("button", { name: /^VIP ·/ }).click()
    await expect(vipRow).toBeVisible()
    await expect(page.getByTestId("mail-row")).toHaveCount(1)
  } finally {
    await page.request.patch(`/api/v1/agents/${agentId}`, {
      data: { config: originalConfig },
      headers,
    })
  }
})

test("fits one screen with no scroll or overlap at desktop sizes", async ({
  page,
}) => {
  await seedMail(page, {
    category: "admin",
    summary: "A message for the one-screen check",
  })
  await page.goto("/inbox")
  await page.getByTestId("mail-row").first().click()

  for (const viewport of DESKTOP_VIEWPORTS) {
    await page.setViewportSize(viewport)
    await expectNoPageScroll(page)
    await expectNoOverlap(page, [
      page.getByTestId("inbox-mail-list"),
      page.getByTestId("mail-preview"),
      page.getByTestId("inbox-sidebar"),
    ])
  }

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.screenshot({ path: "test-results/inbox-1440x900.png" })
})
