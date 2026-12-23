import { expect, type Page, test } from "@playwright/test"

// A unique action_type per call: the dev database isn't reset between e2e
// runs yet (e2e test isolation is deferred), and the backend refuses to
// register a second executor for the same action_type.
type SeedOptions = {
  payloadSummary?: string
  agentSlug?: string
  payload?: Record<string, unknown>
  editable?: boolean
  expiresInHours?: number
}

function seedApproval(
  page: Page,
  options: SeedOptions = {},
): Promise<{ approval_id: string; actionType: string }> {
  const actionType = `test_approval_${crypto.randomUUID()}`
  return page.request
    .post(
      `/api/v1/private/agents/${options.agentSlug ?? "meteo"}/seed-approval`,
      {
        data: {
          action_type: actionType,
          payload_summary: options.payloadSummary ?? "Needs your decision",
          payload: options.payload ?? { foo: "bar" },
          editable: options.editable ?? false,
          expires_in_hours: options.expiresInHours ?? 24,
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
  await expect(historyRow.getByText("approved", { exact: true })).toBeVisible()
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

const EDITABLE_PAYLOAD = {
  message: "Water the plants",
  priority: 2,
  channel: "in_app",
  notify: false,
}

async function readApproval(
  page: Page,
  approvalId: string,
): Promise<Record<string, unknown>> {
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  const response = await page.request.get("/api/v1/agents/approvals", {
    headers: { Authorization: `Bearer ${token}` },
  })
  const body = await response.json()
  return body.data.find((a: { id: string }) => a.id === approvalId)
}

test("edits a payload with the form, then approves it", async ({ page }) => {
  const { approval_id, actionType } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const row = page.getByTestId(`approval-${approval_id}`)
  await row.getByRole("button", { name: "Edit" }).click()

  const form = row.getByRole("form", { name: "Edit payload" })
  await expect(form.getByLabel("Message")).toHaveValue("Water the plants")
  await form.getByLabel("Message").fill("Water the plants twice")
  await form.getByLabel("Priority").fill("4")
  await form.getByRole("combobox").click()
  await page.getByRole("option", { name: "telegram" }).click()
  await form.getByLabel("Notify").check()
  await form.getByRole("button", { name: "Approve with changes" }).click()

  await expect(page.getByText(actionType)).toHaveCount(0)
  await page.getByRole("tab", { name: /History/ }).click()
  const historyRow = page.getByTestId(`approval-${approval_id}`)
  await expect(historyRow.getByText("approved", { exact: true })).toBeVisible()
  await expect(historyRow.getByText("edited", { exact: true })).toBeVisible()

  // The executed payload is the edit; the agent's original is kept.
  const approval = await readApproval(page, approval_id)
  expect(approval.payload).toEqual({
    message: "Water the plants twice",
    priority: 4,
    channel: "telegram",
    notify: true,
  })
  expect(approval.original_payload).toEqual(EDITABLE_PAYLOAD)
})

test("blocks an out-of-range edit in the form before sending it", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const row = page.getByTestId(`approval-${approval_id}`)
  await row.getByRole("button", { name: "Edit" }).click()
  const form = row.getByRole("form", { name: "Edit payload" })
  await form.getByLabel("Priority").fill("9")
  await form.getByRole("button", { name: "Approve with changes" }).click()

  await expect(form.getByText("Must be at most 5")).toBeVisible()
  expect((await readApproval(page, approval_id)).status).toBe("pending")
})

test("shows the server's validation error for a raw JSON edit", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const row = page.getByTestId(`approval-${approval_id}`)
  await row.getByRole("button", { name: "Edit" }).click()
  await row.getByRole("button", { name: "Advanced: edit raw JSON" }).click()
  await row
    .getByLabel("Payload (JSON)")
    .fill(JSON.stringify({ ...EDITABLE_PAYLOAD, priority: 99 }))
  await row.getByRole("button", { name: "Approve with changes" }).click()

  await expect(row.getByText(/^priority: /)).toBeVisible()
  expect((await readApproval(page, approval_id)).status).toBe("pending")
})

test("offers no edit for an action type without a payload schema", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page)

  await page.goto("/agents/approvals")
  const row = page.getByTestId(`approval-${approval_id}`)
  await expect(row.getByRole("button", { name: "Approve" })).toBeVisible()
  await expect(row.getByRole("button", { name: "Edit" })).toHaveCount(0)
})

test("shows an already-expired approval in History without actions", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, { expiresInHours: -1 })

  await page.goto("/agents/approvals")
  await page.getByRole("tab", { name: /History/ }).click()
  const row = page.getByTestId(`approval-${approval_id}`)
  await expect(row.getByText("expired", { exact: true })).toBeVisible()
  await expect(row.getByRole("button")).toHaveCount(0)
})

test("an approval that expires while open stops offering a decision", async ({
  page,
}) => {
  // ~4 seconds from now.
  const { approval_id } = await seedApproval(page, {
    expiresInHours: 4 / 3600,
  })

  await page.goto("/agents/approvals")
  const row = page.getByTestId(`approval-${approval_id}`)
  await expect(row.getByText(/Expires in \d+s/)).toBeVisible()

  // No reload: the countdown hits zero, the buttons go, and the refetch
  // lets the server's expiry sweep move it to History.
  await expect(row).toHaveCount(0, { timeout: 15_000 })
  await page.getByRole("tab", { name: /History/ }).click()
  await expect(
    page
      .getByTestId(`approval-${approval_id}`)
      .getByText("expired", { exact: true }),
  ).toBeVisible()
})
