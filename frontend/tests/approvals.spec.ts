import { expect, type Locator, type Page, test } from "@playwright/test"

// A unique action_type per call: the dev database isn't reset between e2e
// runs yet (e2e test isolation is deferred), and the backend refuses to
// register a second executor for the same action_type.
type SeedOptions = {
  payloadSummary?: string
  agentSlug?: string
  payload?: Record<string, unknown>
  editable?: boolean
  executorFails?: boolean
  expiresInHours?: number
}

type Seeded = { approval_id: string; actionType: string }

async function seedApproval(
  page: Page,
  options: SeedOptions = {},
): Promise<Seeded> {
  const actionType = `test_approval_${crypto.randomUUID()}`
  const response = await page.request.post(
    `/api/v1/private/agents/${options.agentSlug ?? "meteo"}/seed-approval`,
    {
      data: {
        action_type: actionType,
        payload_summary: options.payloadSummary ?? "Needs your decision",
        payload: options.payload ?? { foo: "bar" },
        editable: options.editable ?? false,
        executor_fails: options.executorFails ?? false,
        expires_in_hours: options.expiresInHours ?? 24,
      },
    },
  )
  expect(response.ok()).toBe(true)
  return { ...(await response.json()), actionType }
}

function row(page: Page, approvalId: string): Locator {
  return page.getByTestId(`approval-${approvalId}`)
}

async function openHistory(page: Page): Promise<void> {
  await page.getByRole("tab", { name: /History/ }).click()
}

const EDITABLE_PAYLOAD = {
  reference: "REF-2041",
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

test("shows a pending approval and approves it", async ({ page }) => {
  const { approval_id } = await seedApproval(page, {
    payloadSummary: "Approve me",
  })

  await page.goto("/agents/approvals")
  await expect(row(page, approval_id).getByText("Approve me")).toBeVisible()
  await expect(
    row(page, approval_id).getByText("pending", { exact: true }),
  ).toBeVisible()
  await expect(row(page, approval_id).getByText(/^Expires in /)).toBeVisible()

  // Radix Tabs only renders the selected tab, so approving removes the row
  // from Pending; its resolved status is checked from History instead.
  await row(page, approval_id).getByRole("button", { name: "Approve" }).click()
  await expect(row(page, approval_id)).toHaveCount(0)
  // Focus lands on the heading, not on nothing, once the row has moved.
  await expect(page.getByRole("heading", { name: "Approvals" })).toBeFocused()

  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("approved", { exact: true }),
  ).toBeVisible()
  await expect(row(page, approval_id).getByRole("button")).toHaveCount(0)
})

test("rejects a pending approval", async ({ page }) => {
  const { approval_id } = await seedApproval(page, {
    payloadSummary: "Reject me",
  })

  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Reject" }).click()
  await expect(row(page, approval_id)).toHaveCount(0)

  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("rejected", { exact: true }),
  ).toBeVisible()
})

test("moves a resolved approval from Pending to History", async ({ page }) => {
  const { approval_id } = await seedApproval(page)

  await page.goto("/agents/approvals")
  await expect(page.getByRole("tab", { name: /Pending/ })).toHaveText(
    /Pending \([1-9]\d*\)/,
  )
  await row(page, approval_id).getByRole("button", { name: "Reject" }).click()

  await expect(row(page, approval_id)).toHaveCount(0)
  await openHistory(page)
  await expect(row(page, approval_id)).toBeVisible()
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
  await expect(row(page, approval_id)).toHaveAttribute("aria-current", "true")
  await expect(
    row(page, approval_id).getByText("from notification"),
  ).toBeVisible()
})

test("a notification opened from the inbox itself switches to the right tab", async ({
  page,
}) => {
  const summary = `Already resolved ${crypto.randomUUID()}`
  const { approval_id } = await seedApproval(page, { payloadSummary: summary })

  // Resolve it, then sit on the Pending tab of the inbox.
  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Reject" }).click()
  await expect(row(page, approval_id)).toHaveCount(0)

  // Same route, only the search param changes: the History tab must open.
  await page.getByRole("button", { name: "Notifications" }).click()
  await page.getByRole("menuitem").filter({ hasText: summary }).click()

  await expect(page.getByRole("tab", { name: /History/ })).toHaveAttribute(
    "aria-selected",
    "true",
  )
  await expect(row(page, approval_id)).toHaveAttribute("aria-current", "true")
})

test("shows the pending-approvals count on the Agents nav item", async ({
  page,
}) => {
  await seedApproval(page)

  await page.goto("/")
  await expect(page.getByTestId("nav-badge-Agents")).toHaveText(/^([1-9]|9\+)/)
  await expect(
    page.getByRole("link", { name: /Agents.*\d+ pending approvals?/ }),
  ).toBeVisible()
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
  await expect(row(page, meteo.approval_id)).toBeVisible()
  await expect(row(page, centinela.approval_id)).toHaveCount(0)

  const clear = page.getByRole("link", { name: "Clear agent filter" })
  const box = await clear.boundingBox()
  expect(box?.width).toBeGreaterThanOrEqual(44)
  expect(box?.height).toBeGreaterThanOrEqual(44)
  await clear.click()
  await expect(row(page, centinela.approval_id)).toBeVisible()
})

test("edits a payload with the form, then approves it", async ({ page }) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Edit" }).click()

  const form = row(page, approval_id).getByRole("form", {
    name: "Edit payload",
  })
  await expect(form.getByLabel("Reference")).toBeDisabled()
  await expect(form.getByLabel("Message")).toHaveValue("Water the plants")
  await form.getByLabel("Message").fill("Water the plants twice")
  await form.getByLabel("Priority").fill("4")
  await form.getByRole("combobox").click()
  await page.getByRole("option", { name: "telegram" }).click()
  await form.getByLabel("Notify").check()
  await form.getByRole("button", { name: "Approve with changes" }).click()

  await expect(row(page, approval_id)).toHaveCount(0)
  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("approved", { exact: true }),
  ).toBeVisible()
  await expect(
    row(page, approval_id).getByText("edited", { exact: true }),
  ).toBeVisible()

  // The executed payload is the edit; the agent's original is kept.
  const approval = await readApproval(page, approval_id)
  expect(approval.payload).toEqual({
    reference: "REF-2041",
    message: "Water the plants twice",
    priority: 4,
    channel: "telegram",
    notify: true,
  })
  expect(approval.original_payload).toEqual(EDITABLE_PAYLOAD)
})

test("an untouched form approves without recording an edit", async ({
  page,
}) => {
  const { notify: _absent, ...withoutNotify } = EDITABLE_PAYLOAD
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: withoutNotify,
  })

  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Edit" }).click()
  await row(page, approval_id)
    .getByRole("button", { name: "Approve with changes" })
    .click()
  await expect(row(page, approval_id)).toHaveCount(0)

  const approval = await readApproval(page, approval_id)
  expect(approval.status).toBe("approved")
  expect(approval.edited_payload).toBeNull()
})

test("blocks an out-of-range edit in the form before sending it", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Edit" }).click()
  const form = row(page, approval_id).getByRole("form", {
    name: "Edit payload",
  })
  await form.getByLabel("Priority").fill("9")
  await form.getByRole("button", { name: "Approve with changes" }).click()

  await expect(form.getByText("Must be at most 5")).toBeVisible()
  await expect(form.getByRole("alert")).toHaveText(/Fix 1 field below/)
  await expect(form.getByLabel("Priority")).toBeFocused()
  expect((await readApproval(page, approval_id)).status).toBe("pending")
})

test("shows the server's validation error for a raw JSON edit, then clears it", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const target = row(page, approval_id)
  await target.getByRole("button", { name: "Edit" }).click()
  await target.getByRole("button", { name: "Advanced: edit raw JSON" }).click()
  const json = target.getByLabel("Payload (JSON)")
  await json.fill(JSON.stringify({ ...EDITABLE_PAYLOAD, priority: 99 }))
  await target.getByRole("button", { name: "Approve with changes" }).click()

  const alert = target.getByRole("alert")
  await expect(alert).toContainText("priority: ")
  expect((await readApproval(page, approval_id)).status).toBe("pending")

  // Editing again drops the stale server message.
  await json.fill(JSON.stringify({ ...EDITABLE_PAYLOAD, priority: 3 }))
  await expect(alert).toHaveCount(0)
})

test("refuses an edit that changes a read-only field", async ({ page }) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const target = row(page, approval_id)
  await target.getByRole("button", { name: "Edit" }).click()
  await target.getByRole("button", { name: "Advanced: edit raw JSON" }).click()
  await target
    .getByLabel("Payload (JSON)")
    .fill(JSON.stringify({ ...EDITABLE_PAYLOAD, reference: "REF-9999" }))
  await target.getByRole("button", { name: "Approve with changes" }).click()

  await expect(target.getByRole("alert")).toContainText(
    "reference: This field can't be changed",
  )
  expect((await readApproval(page, approval_id)).status).toBe("pending")
})

test("moves focus into the editor and back to Edit on cancel", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })

  await page.goto("/agents/approvals")
  const target = row(page, approval_id)
  await target.getByRole("button", { name: "Edit" }).click()
  // Reference is read-only (disabled), so focus lands on Message.
  await expect(target.getByLabel("Message")).toBeFocused()

  await target.getByRole("button", { name: "Cancel" }).click()
  await expect(target.getByRole("button", { name: "Edit" })).toBeFocused()
})

test("offers no edit for an action type without a payload schema", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page)

  await page.goto("/agents/approvals")
  await expect(
    row(page, approval_id).getByRole("button", { name: "Approve" }),
  ).toBeVisible()
  await expect(
    row(page, approval_id).getByRole("button", { name: "Edit" }),
  ).toHaveCount(0)
})

test("an approval whose action fails ends as failed, with the reason", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, { executorFails: true })

  await page.goto("/agents/approvals")
  await row(page, approval_id).getByRole("button", { name: "Approve" }).click()

  await expect(
    page.getByText("approved, but the action failed: seeded executor failure"),
  ).toBeVisible()
  await expect(row(page, approval_id)).toHaveCount(0)
  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("failed", { exact: true }),
  ).toBeVisible()
  await expect(
    row(page, approval_id).getByText(
      "The action failed: seeded executor failure",
    ),
  ).toBeVisible()
})

test("shows an already-expired approval in History without actions", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, { expiresInHours: -1 })

  await page.goto("/agents/approvals")
  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("expired", { exact: true }),
  ).toBeVisible()
  await expect(row(page, approval_id).getByRole("button")).toHaveCount(0)
})

test("an approval that expires while open is moved by the server's answer", async ({
  page,
}) => {
  // ~4 seconds from now.
  const { approval_id } = await seedApproval(page, {
    expiresInHours: 4 / 3600,
  })

  await page.goto("/agents/approvals")
  await expect(
    row(page, approval_id).getByText(/Expires in \d+s/),
  ).toBeVisible()

  // No reload: the countdown reaches zero, the inbox refetches, and the
  // server's expiry sweep moves it to History.
  await expect(row(page, approval_id)).toHaveCount(0, { timeout: 15_000 })
  await openHistory(page)
  await expect(
    row(page, approval_id).getByText("expired", { exact: true }),
  ).toBeVisible()
})

test("after a server rejection, typing in another field keeps focus", async ({
  page,
}) => {
  const { approval_id } = await seedApproval(page, {
    editable: true,
    payload: EDITABLE_PAYLOAD,
  })
  // A field-level 422 the client-side checks can't produce on their own.
  await page.route(`**/agents/approvals/${approval_id}/decision`, (route) =>
    route.fulfill({
      status: 422,
      contentType: "application/json",
      body: JSON.stringify({
        detail: [
          {
            loc: ["body", "edited_payload", "message"],
            msg: "Rejected by the server",
            type: "value_error",
          },
        ],
      }),
    }),
  )

  await page.goto("/agents/approvals")
  const target = row(page, approval_id)
  await target.getByRole("button", { name: "Edit" }).click()
  await target.getByLabel("Message").fill("Water the plants today")
  await target.getByRole("button", { name: "Approve with changes" }).click()

  await expect(target.getByText("Rejected by the server")).toBeVisible()
  await expect(target.getByLabel("Message")).toBeFocused()

  const priority = target.getByLabel("Priority")
  await priority.click()
  await priority.press("Backspace")
  await priority.pressSequentially("34")
  await expect(priority).toBeFocused()
  await expect(priority).toHaveValue("34")
  // Editing Message clears its server error without moving focus.
  await target.getByLabel("Message").pressSequentially("!")
  await expect(target.getByText("Rejected by the server")).toHaveCount(0)
  await expect(target.getByLabel("Message")).toBeFocused()
})
