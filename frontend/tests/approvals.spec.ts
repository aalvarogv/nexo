import { expect, type Page, test } from "@playwright/test"

// A unique action_type per call: the dev database isn't reset between e2e
// runs (CLAUDE.md "Deferred: e2e test isolation"), and the backend refuses
// to register a second executor for the same action_type.
function seedApproval(
  page: Page,
  options: { payloadSummary?: string; agentSlug?: string } = {},
): Promise<{ approval_id: string; actionType: string }> {
  const actionType = `test_approval_${crypto.randomUUID()}`
  return page.request
    .post(
      `/api/v1/private/agents/${options.agentSlug ?? "meteo"}/seed-approval`,
      {
        data: {
          action_type: actionType,
          payload_summary: options.payloadSummary ?? "Needs your decision",
          payload: { foo: "bar" },
        },
      },
    )
    .then(async (response) => ({ ...(await response.json()), actionType }))
}

test("shows a pending approval and approves it", async ({ page }) => {
  const { actionType } = await seedApproval(page, {
    payloadSummary: "Approve me",
  })

  await page.goto("/agents/approvals")
  const row = page.getByText(actionType).locator("xpath=ancestor::li")
  await expect(row.getByText("Approve me")).toBeVisible()
  await expect(row.getByText("pending")).toBeVisible()

  // Approving moves it out of the (active) Pending tab's content — Radix
  // Tabs only renders the selected tab, so the row itself disappears here;
  // its resolved status is checked from the History tab instead.
  await row.getByRole("button", { name: "Approve" }).click()
  await expect(page.getByText(actionType)).toHaveCount(0)

  await page.getByRole("tab", { name: /History/ }).click()
  const historyRow = page.getByText(actionType).locator("xpath=ancestor::li")
  await expect(historyRow.getByText("approved")).toBeVisible()
  await expect(historyRow.getByRole("button", { name: "Approve" })).toHaveCount(
    0,
  )
})

test("rejects a pending approval", async ({ page }) => {
  const { actionType } = await seedApproval(page, {
    payloadSummary: "Reject me",
  })

  await page.goto("/agents/approvals")
  const row = page.getByText(actionType).locator("xpath=ancestor::li")
  await row.getByRole("button", { name: "Reject" }).click()
  await expect(page.getByText(actionType)).toHaveCount(0)

  await page.getByRole("tab", { name: /History/ }).click()
  const historyRow = page.getByText(actionType).locator("xpath=ancestor::li")
  await expect(historyRow.getByText("rejected")).toBeVisible()
})

test("moves a resolved approval from Pending to History", async ({ page }) => {
  const { actionType } = await seedApproval(page)

  await page.goto("/agents/approvals")
  const pendingTab = page.getByRole("tab", { name: /Pending/ })
  const historyTab = page.getByRole("tab", { name: /History/ })

  await expect(pendingTab).toHaveText(/Pending \([1-9]\d*\)/)
  const row = page.getByText(actionType).locator("xpath=ancestor::li")
  await row.getByRole("button", { name: "Reject" }).click()

  await expect(page.getByText(actionType)).toHaveCount(0)
  await historyTab.click()
  await expect(page.getByText(actionType)).toBeVisible()
})

test("links to the approvals inbox from the Agents overview", async ({
  page,
}) => {
  await page.goto("/agents")
  await page.getByRole("link", { name: "View approvals" }).click()
  await expect(page).toHaveURL("/agents/approvals")
  await expect(page.getByRole("heading", { name: "Approvals" })).toBeVisible()
})

test("a new approval's notification links straight to it in the inbox", async ({
  page,
}) => {
  const summary = `Notify me ${crypto.randomUUID()}`
  const { approval_id } = await seedApproval(page, { payloadSummary: summary })

  await page.goto("/")
  await page.getByRole("button", { name: "Notifications" }).click()
  await page.getByRole("menuitem").filter({ hasText: summary }).click()

  await expect(page).toHaveURL(`/agents/approvals?approval=${approval_id}`)
  await expect(page.getByTestId(`approval-${approval_id}`)).toHaveAttribute(
    "aria-current",
    "true",
  )
})

test("shows the pending-approvals count on the Agents nav item", async ({
  page,
}) => {
  await seedApproval(page)

  await page.goto("/")
  await expect(page.getByTestId("nav-badge-Agents")).toHaveText(/^([1-9]|9\+)/)
})

test.describe("on a phone-sized screen", () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test("shows the pending-approvals count on the Agents tab", async ({
    page,
  }) => {
    await seedApproval(page)

    await page.goto("/")
    await expect(page.getByTestId("tab-badge-Agents")).toBeVisible()
  })
})

test("links from an agent's page to the inbox filtered to that agent", async ({
  page,
}) => {
  const meteo = await seedApproval(page)
  const centinela = await seedApproval(page, { agentSlug: "centinela" })

  await page.goto("/agents")
  await page.getByRole("link", { name: /Meteo/ }).click()
  await page.getByRole("link", { name: /^Approvals/ }).click()

  await expect(page).toHaveURL(/\/agents\/approvals\?agent=/)
  await expect(page.getByText("Agent: Meteo")).toBeVisible()
  await expect(page.getByText(meteo.actionType)).toBeVisible()
  await expect(page.getByText(centinela.actionType)).toHaveCount(0)

  await page.getByRole("link", { name: "Clear agent filter" }).click()
  await expect(page.getByText(centinela.actionType)).toBeVisible()
})
