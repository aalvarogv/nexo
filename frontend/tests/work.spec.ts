import { expect, type Page, test } from "@playwright/test"
import {
  DESKTOP_VIEWPORTS,
  expectNoOverlap,
  expectNoPageScroll,
} from "./utils/one-screen"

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

// Fit score only; `seed-offer` always matches ["python", "sql"] and
// leaves nothing missing (app/api/routes/private.py), so this can't drive
// the exact offers_pct shown — other tests seed offers into the same
// shared e2e database in parallel. It only proves the card renders a
// skill it's seeded to match.
async function seedOffer(page: Page): Promise<{ title: string }> {
  const tag = crypto.randomUUID().slice(0, 8)
  const title = `Data Analyst ${tag}`
  const response = await page.request.post(
    "/api/v1/private/agents/florentino/seed-offer",
    { data: { title, company: `Skills Co ${tag}` } },
  )
  expect(response.ok()).toBeTruthy()
  return { title }
}

async function seedSlot(
  page: Page,
  data: { draft: string; topic: string },
): Promise<void> {
  const response = await page.request.post(
    "/api/v1/private/agents/mourinho/seed-slot",
    { data },
  )
  expect(response.ok()).toBeTruthy()
}

test("shows the check-in card on Work and saves an answer", async ({
  page,
}) => {
  await page.goto("/work?view=brand")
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

test("the Jobs/Brand switch toggles between the two views", async ({
  page,
}) => {
  await page.goto("/work")
  await expect(page.getByTestId("applications-board")).toBeVisible()

  await page.getByRole("radio", { name: "Brand" }).click()
  await expect(
    page.getByRole("heading", { name: "Check-in with Mourinho" }),
  ).toBeVisible()

  await page.getByRole("radio", { name: "Jobs" }).click()
  await expect(page.getByTestId("applications-board")).toBeVisible()
})

test("a skill a tracked offer matches shows up on the card", async ({
  page,
}) => {
  await seedOffer(page)
  await page.goto("/work")
  await expect(page.getByText("What the market asks for")).toBeVisible()
  // seed-offer always matches ["python", "sql"] (private.py) — some
  // tracked offer mentioning them must exist once this test has seeded one,
  // whatever else parallel tests have also seeded.
  await expect(page.getByText(/sql/i).first()).toBeVisible()
})

test("a drafted LinkedIn post opens in a side drawer, not inline", async ({
  page,
}) => {
  const topic = `Seeded for the drawer ${crypto.randomUUID().slice(0, 8)}`
  await seedSlot(page, {
    draft: "A lesson I didn't expect: the drawer works.",
    topic,
  })

  await page.goto("/work?view=brand")
  const reviewButton = page.getByRole("button", { name: /^Review draft for/ })
  await expect(reviewButton).toBeVisible()
  // The card's own grid must stay compact — no draft text inline in it.
  await expect(
    page.getByTestId("content-plan").getByText("didn't expect"),
  ).toHaveCount(0)

  await reviewButton.click()
  const drawer = page.getByRole("dialog")
  await expect(drawer).toBeVisible()
  await expect(
    drawer.getByRole("button", { name: "Approve draft" }),
  ).toBeVisible()
})

for (const view of ["jobs", "brand"] as const) {
  test(`fits one screen with no scroll or overlap at desktop sizes (${view})`, async ({
    page,
  }) => {
    await page.goto(`/work?view=${view}`)

    for (const viewport of DESKTOP_VIEWPORTS) {
      await page.setViewportSize(viewport)
      await expectNoPageScroll(page)
      await expectNoOverlap(
        page,
        view === "jobs"
          ? [
              page.getByTestId("work-hero"),
              page.getByTestId("new-offers"),
              page.getByTestId("applications-board"),
              page.getByTestId("skills-demand"),
            ]
          : [
              page.getByTestId("checkin-card"),
              page.getByTestId("content-plan"),
              page.getByTestId("company-news"),
            ],
      )
    }

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.screenshot({ path: `test-results/work-${view}-1440x900.png` })
  })
}
