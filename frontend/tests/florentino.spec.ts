import { expect, type Page, test } from "@playwright/test"

// Unique names per call: tests run in parallel against one database.
async function seedOffer(
  page: Page,
  data: { news?: string[]; fit_score?: number } = {},
): Promise<{ title: string; company: string }> {
  const tag = crypto.randomUUID().slice(0, 8)
  const title = `Junior Data Scientist ${tag}`
  const company = `Datos Prueba ${tag}`
  const response = await page.request.post(
    "/api/v1/private/agents/florentino/seed-offer",
    { data: { title, company, ...data } },
  )
  expect(response.ok()).toBeTruthy()
  return { title, company }
}

async function openFlorentino(page: Page): Promise<void> {
  await page.goto("/agents")
  await page.getByRole("link", { name: /^Florentino\b/ }).click()
  await expect(
    page.getByRole("heading", { name: "Florentino", exact: true }),
  ).toBeVisible()
}

test("tracking an offer creates an application with its prep pack and brief", async ({
  page,
}) => {
  const { title, company } = await seedOffer(page, { news: ["funding"] })

  await openFlorentino(page)
  const row = page.getByTestId("offer-row").filter({ hasText: title })
  await expect(row.getByText("75 · high fit")).toBeVisible()
  await expect(row.getByText("Matches: python, sql")).toBeVisible()
  await row.getByRole("button", { name: "Track application" }).click()
  await expect(
    page.getByText("Application created, with its preparation pack"),
  ).toBeVisible()

  await page.goto("/applications")
  await page.getByPlaceholder("Filter by company").fill(company)
  await page.getByTestId("application-row").filter({ hasText: title }).click()

  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  await expect(page.getByText(`Dear ${company} hiring team,`)).toBeVisible()
  await expect(
    page.getByRole("link", { name: /Apply on the company's site/ }),
  ).toHaveAttribute("href", /^https:\/\//)
  const news = page.getByTestId("news-list")
  await expect(news.getByText("funding", { exact: true })).toBeVisible()
  await expect(
    news.getByRole("link", { name: /news\.example/ }),
  ).toHaveAttribute("rel", "noopener noreferrer")
})

test("a company without news says so instead of inventing any", async ({
  page,
}) => {
  const { title } = await seedOffer(page)

  await openFlorentino(page)
  await page
    .getByTestId("offer-row")
    .filter({ hasText: title })
    .getByRole("button", { name: "Track application" })
    .click()
  await expect(
    page.getByText("Application created, with its preparation pack"),
  ).toBeVisible()
  await page.goto("/applications")
  await page.getByTestId("application-row").filter({ hasText: title }).click()

  await expect(
    page.getByText("No relevant news found in the last 90 days."),
  ).toBeVisible()
})

test("adds an application by hand, changes its status and filters by it", async ({
  page,
}) => {
  const company = `Panel Prueba ${crypto.randomUUID().slice(0, 8)}`

  await page.goto("/applications")
  await page.getByRole("button", { name: "Add application" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Company", { exact: true }).fill(company)
  await dialog.getByLabel("Role").fill("Data Analyst")
  await dialog.getByLabel("Offer link (optional)").fill("javascript:alert(1)")
  await dialog.getByRole("button", { name: "Save" }).click()
  await expect(
    dialog.getByText("Use a link starting with https://"),
  ).toBeVisible()
  await dialog
    .getByLabel("Offer link (optional)")
    .fill("https://jobs.example/1")
  await dialog.getByRole("button", { name: "Save" }).click()
  await expect(page.getByText("Application added")).toBeVisible()

  await page.getByPlaceholder("Filter by company").fill(company)
  await page.getByTestId("application-row").filter({ hasText: company }).click()
  await page.getByLabel("Status").selectOption("interview")
  await page.getByRole("button", { name: "Save changes" }).click()
  await expect(page.getByText("Application updated")).toBeVisible()

  await page.getByRole("link", { name: "← All applications" }).click()
  await page.getByRole("button", { name: "interview", exact: true }).click()
  await page.getByPlaceholder("Filter by company").fill(company)
  const row = page.getByTestId("application-row").filter({ hasText: company })
  await expect(row.getByText("interview", { exact: true })).toBeVisible()
})

test("saving the CV shows its size but never its text", async ({ page }) => {
  const text = `Synthetic CV ${crypto.randomUUID()} Python SQL pandas`

  await openFlorentino(page)
  await page.getByLabel("Or paste it").fill(text)
  await page.getByRole("button", { name: /Save CV|Replace CV/ }).click()

  await expect(page.getByText("CV saved")).toBeVisible()
  await expect(page.getByTestId("cv-status")).toContainText(
    `${text.length} characters`,
  )
  await expect(page.getByText(text)).toHaveCount(0)
})
