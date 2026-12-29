import { expect, test } from "@playwright/test"

// The daily check-in card used to live on Today; the UI review moves it to
// Work (CheckinCard itself is untouched, just not rendered anywhere until
// that PR). Its own e2e coverage moves with it — see that PR.

test("shows the knowledge base with its sources and saves a reference post", async ({
  page,
}) => {
  const text = `A post I liked ${crypto.randomUUID().slice(0, 8)}`

  await page.goto("/agents")
  await page.getByRole("link", { name: /^Mourinho\b/ }).click()
  await expect(
    page.getByRole("heading", { name: "Mourinho", exact: true }),
  ).toBeVisible()
  await expect(page.getByText("Mourinho never posts.")).toBeVisible()
  await expect(
    page.getByRole("link", { name: /LinkedIn Creators FAQ/ }).first(),
  ).toHaveAttribute("rel", "noopener noreferrer")

  await page.getByLabel("Paste a post you'd like to learn from").fill(text)
  await page.getByRole("button", { name: "Save reference" }).click()
  await expect(page.getByText(text)).toBeVisible()
})

test("edits a planned draft, sees the checks, and logs it as published", async ({
  page,
}) => {
  const topic = `Seeded topic ${crypto.randomUUID().slice(0, 8)}`
  const response = await page.request.post(
    "/api/v1/private/agents/mourinho/seed-slot",
    {
      data: {
        draft: "A lesson I didn't expect: tests first.\n\n#Python",
        topic,
      },
    },
  )
  expect(response.ok()).toBeTruthy()

  await page.goto("/agents")
  await page.getByRole("link", { name: /^Mourinho\b/ }).click()
  const slot = page.getByTestId("slot-card").filter({ hasText: topic })
  await expect(
    slot.getByText("Passes the knowledge-base checks."),
  ).toBeVisible()

  await slot.getByLabel("Draft").fill("Like if you agree #a #b #c #d")
  await slot.getByRole("button", { name: "Save draft" }).click()
  await expect(page.getByText("Post updated")).toBeVisible()
  const edited = page.getByTestId("slot-card").filter({ hasText: topic })
  await expect(edited.getByText("engagement bait")).toBeVisible()
  await expect(edited.getByText("more than 3 hashtags")).toBeVisible()

  await edited.getByText("I posted it — log the link and metrics").click()
  await edited.getByLabel("Post link").fill("https://www.linkedin.com/posts/x")
  await edited.getByLabel("impressions").fill("120")
  await edited.getByRole("button", { name: "Save as published" }).click()
  await expect(
    page
      .getByTestId("slot-card")
      .filter({ hasText: topic })
      .getByText("published", { exact: true }),
  ).toBeVisible()
})
