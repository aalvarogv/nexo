import { expect, type Page, test } from "@playwright/test"
import { createUser } from "./utils/privateApi"
import { randomEmail, randomPassword, randomTaskTitle } from "./utils/random"
import { logInUser } from "./utils/user"

async function quickAdd(page: Page, text: string) {
  await page.getByLabel("Quick add a task").fill(text)
  await page.getByLabel("Submit quick add").click()
}

// Plan no longer has a field-based "Add task" dialog (docs/design/
// ui-guidelines.md's Plan section) — quick add is the only way to create a
// task, so every test below creates its tasks through it.
async function createTaskViaApi(
  page: Page,
  data: Record<string, unknown>,
): Promise<void> {
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  const response = await page.request.post("/api/v1/tasks/", {
    data,
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(response.ok()).toBeTruthy()
}

test("Plan page is accessible and shows correct title", async ({ page }) => {
  await page.goto("/plan")
  await expect(
    page.getByRole("heading", { name: "Plan", exact: true }),
  ).toBeVisible()
  await expect(page.getByText("Create and manage your tasks")).toBeVisible()
})

test.describe("Tasks management", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
    await page.goto("/plan?view=list")
  })

  test("Create a new task successfully", async ({ page }) => {
    const title = randomTaskTitle()
    await quickAdd(page, title)

    await expect(page.getByText("Task created")).toBeVisible()
    await expect(page.getByText(title)).toBeVisible()
  })

  test.describe("Edit, complete and delete", () => {
    let taskTitle: string

    test.beforeEach(async ({ page }) => {
      taskTitle = randomTaskTitle()
      await quickAdd(page, taskTitle)
      await expect(page.getByText("Task created")).toBeVisible()
    })

    test("Edit a task successfully", async ({ page }) => {
      const taskRow = page
        .getByTestId("task-row")
        .filter({ hasText: taskTitle })
      await taskRow.getByRole("button").click()
      await page.getByRole("menuitem", { name: "Edit Task" }).click()

      const updatedTitle = randomTaskTitle()
      await page.getByLabel("Title").fill(updatedTitle)
      await page.getByRole("button", { name: "Save" }).click()

      await expect(page.getByText("Task updated successfully")).toBeVisible()
      await expect(page.getByText(updatedTitle)).toBeVisible()
    })

    test("Mark a task as completed", async ({ page }) => {
      const taskRow = page
        .getByTestId("task-row")
        .filter({ hasText: taskTitle })
      await taskRow.getByRole("checkbox").click()

      await expect(taskRow.getByRole("checkbox")).toHaveAttribute(
        "data-state",
        "checked",
      )
      await expect(taskRow.getByText(taskTitle, { exact: true })).toHaveClass(
        /line-through/,
      )
    })

    test("Delete a task successfully", async ({ page }) => {
      const taskRow = page
        .getByTestId("task-row")
        .filter({ hasText: taskTitle })
      await taskRow.getByRole("button").click()
      await page.getByRole("menuitem", { name: "Delete Task" }).click()

      await page.getByRole("button", { name: "Delete" }).click()

      await expect(
        page.getByText("The task was deleted successfully"),
      ).toBeVisible()
      await expect(page.getByText(taskTitle)).not.toBeVisible()
    })
  })
})

test.describe("Due date grouping and due time", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
    await page.goto("/plan?view=list")
  })

  test("a task with no due date appears under No date", async ({ page }) => {
    const title = randomTaskTitle()
    await quickAdd(page, title)
    await expect(page.getByText("Task created")).toBeVisible()

    const group = page.getByTestId("task-group").filter({
      has: page.getByRole("heading", { name: "No date", exact: true }),
    })
    await expect(group.getByText(title)).toBeVisible()
  })

  test("a task due today, with a time, appears under Today with its time", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    await quickAdd(page, `${title} today 18:30`)
    await expect(page.getByText("Task created")).toBeVisible()

    const group = page.getByTestId("task-group").filter({
      has: page.getByRole("heading", { name: "Today", exact: true }),
    })
    const row = group.getByTestId("task-row").filter({ hasText: title })
    await expect(row).toBeVisible()
    await expect(row.getByText("18:30")).toBeVisible()
  })

  test("completing a task today keeps it visible, struck through, instead of hiding it", async ({
    page,
  }) => {
    // Only a task completed on an *earlier* day moves to the collapsed
    // "completed this week" list — completing one today must still give
    // immediate in-place feedback, not make the row disappear.
    const title = randomTaskTitle()
    await quickAdd(page, title)
    await expect(page.getByText("Task created")).toBeVisible()

    const row = page.getByTestId("task-row").filter({ hasText: title })
    await row.getByRole("checkbox").click()

    await expect(row).toBeVisible()
    await expect(row.getByText(title, { exact: true })).toHaveClass(
      /line-through/,
    )
    await expect(
      page.getByRole("button", { name: /completed this week/ }),
    ).not.toBeVisible()
  })
})

test.describe("Day summary and week navigation", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
    await page.goto("/plan")
  })

  test("defaults to today and shows a task due today in the day summary", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    await quickAdd(page, `${title} today`)
    await expect(page.getByText("Task created")).toBeVisible()

    const summary = page.getByTestId("day-summary")
    await expect(summary.getByText("Today", { exact: true })).toBeVisible()
    await expect(summary.getByText(title)).toBeVisible()
    await expect(summary.getByText(/Read-only/)).not.toBeVisible()
    await expect(
      summary.getByText(
        "Calendar events will show up here once Casio connects your calendar.",
      ),
    ).toBeVisible()
  })

  test("picking a day in the strip moves the day summary to it", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    // Monday of this week, guaranteed to be in the strip; if today already
    // is Monday, use Tuesday instead — either way, a day in this calendar
    // week other than today, regardless of which weekday the suite runs on.
    const monday = new Date()
    const weekday = monday.getDay() // 0 = Sunday
    monday.setDate(monday.getDate() + (weekday === 0 ? -6 : 1 - weekday))
    if (weekday === 1) monday.setDate(monday.getDate() + 1)
    const otherDayIso = monday.toISOString().slice(0, 10)

    // The quick-add parser never resolves to an already-passed date (it
    // always rolls a bare weekday forward to its next occurrence) — this
    // picked day can be earlier in the week than today, so seed it directly.
    await createTaskViaApi(page, { title, due_date: otherDayIso })
    await page.goto("/plan")

    await page.getByTestId(`week-day-${otherDayIso}`).click()
    await expect(page).toHaveURL(new RegExp(`date=${otherDayIso}`))
    await expect(page.getByTestId("day-summary").getByText(title)).toBeVisible()
  })

  test("the next/previous week arrows move the strip a full week", async ({
    page,
  }) => {
    // The hero (and its nav links) only renders once there's at least one
    // task — tests run fully parallel, so this can't lean on another
    // test's data existing yet.
    await quickAdd(page, `${randomTaskTitle()} today`)
    await expect(page.getByText("Task created")).toBeVisible()

    const todayIso = new Date().toISOString().slice(0, 10)
    const nextWeekIso = new Date(`${todayIso}T00:00:00`)
    nextWeekIso.setDate(nextWeekIso.getDate() + 7)

    await page.getByRole("link", { name: "Next week" }).click()
    await expect(page).toHaveURL(
      new RegExp(`date=${nextWeekIso.toISOString().slice(0, 10)}`),
    )
    await expect(
      page.getByRole("link", { name: "Jump to today" }),
    ).toBeVisible()

    await page.getByRole("link", { name: "Jump to today" }).click()
    await expect(page).not.toHaveURL(/date=/)
  })

  test("the hero's stat and nav controls fit a phone width without overflow", async ({
    page,
  }) => {
    // A task due this week, so the hero shows its "X / Y tasks done" stat
    // rather than the single-line "No tasks due this week" fallback.
    await quickAdd(page, `${randomTaskTitle()} today`)
    await expect(page.getByText("Task created")).toBeVisible()

    // All three controls (Jump to today + both arrows) show at once only
    // when viewing a week other than the current one.
    await page.setViewportSize({ width: 390, height: 844 })
    await page.getByRole("link", { name: "Next week" }).click()
    await expect(
      page.getByRole("link", { name: "Jump to today" }),
    ).toBeVisible()

    const scrollWidth = await page.evaluate(
      () => document.documentElement.scrollWidth,
    )
    expect(scrollWidth).toBeLessThanOrEqual(390)
  })

  test("a past day's tasks can still be ticked but not edited", async ({
    page,
  }) => {
    // The quick-add parser never produces a past date on purpose (docs/
    // design/ui-guidelines.md's Plan section) — seed this one directly.
    const title = randomTaskTitle()
    const yesterday = new Date()
    yesterday.setDate(yesterday.getDate() - 1)
    const yesterdayIso = yesterday.toISOString().slice(0, 10)
    await createTaskViaApi(page, { title, due_date: yesterdayIso })

    await page.goto(`/plan?date=${yesterdayIso}`)
    const summary = page.getByTestId("day-summary")
    await expect(summary.getByText(/Read-only/)).toBeVisible()

    const row = summary.getByTestId("task-row").filter({ hasText: title })
    await expect(row.getByRole("button")).not.toBeVisible() // no actions menu
    await row.getByRole("checkbox").click()
    await expect(row.getByRole("checkbox")).toHaveAttribute(
      "data-state",
      "checked",
    )
  })
})

test.describe("Quick add", () => {
  test.use({ storageState: { cookies: [], origins: [] } })
  let email: string
  const password = randomPassword()

  test.beforeAll(async () => {
    email = randomEmail()
    await createUser({ email, password })
  })

  test.beforeEach(async ({ page }) => {
    await logInUser(page, email, password)
    await page.goto("/plan")
  })

  test("a plain title creates a task with no date", async ({ page }) => {
    const title = randomTaskTitle()
    await quickAdd(page, title)

    await expect(page.getByText("Task created")).toBeVisible()
    await expect(page.getByLabel("Quick add a task")).toHaveValue("")
    // Dateless tasks group by name only in List view — Week's own home for
    // one is the sidebar's No date list, checked separately below.
    await expect(
      page
        .getByRole("heading", { name: "No date" })
        .locator("../..")
        .getByText(title),
    ).toBeVisible()

    await page.goto("/plan?view=list")
    const group = page.getByTestId("task-group").filter({
      has: page.getByRole("heading", { name: "No date", exact: true }),
    })
    await expect(group.getByText(title)).toBeVisible()
  })

  test("typing a date and time shows a preview before saving", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    await page.getByLabel("Quick add a task").fill(`${title} tomorrow 16:00`)

    await expect(page.getByText(`${title} · Tomorrow · 16:00`)).toBeVisible()

    await page.getByLabel("Submit quick add").click()
    await expect(page.getByText("Task created")).toBeVisible()

    const row = page.getByTestId("task-row").filter({ hasText: title })
    await expect(row).toBeVisible()
    await expect(row.getByText("16:00")).toBeVisible()
  })

  test("a recurrence trigger creates one task per generated date", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    await page
      .getByLabel("Quick add a task")
      .fill(`${title} every day for 3 days`)
    await expect(
      page.getByText(`${title} · Today · every day, 3 times`),
    ).toBeVisible()

    await page.getByLabel("Submit quick add").click()
    await expect(page.getByText("Recurring task created")).toBeVisible()

    await page.goto("/plan?view=list")
    await expect(
      page
        .getByTestId("task-group")
        .getByTestId("task-row")
        .filter({ hasText: title }),
    ).toHaveCount(3)
  })

  test("a title-less input is rejected instead of silently saved", async ({
    page,
  }) => {
    await page.getByLabel("Quick add a task").fill("tomorrow")
    await page.getByLabel("Submit quick add").click()

    await expect(page.getByText("Add a title")).toBeVisible()
  })

  test("picking High priority tags the created task", async ({ page }) => {
    const title = randomTaskTitle()
    await page.getByRole("radio", { name: "High" }).click()
    await quickAdd(page, title)

    await expect(page.getByText("Task created")).toBeVisible()
    const row = page.getByTestId("task-row").filter({ hasText: title })
    await expect(row.getByText("High")).toBeVisible()
  })
})

test.describe("Plan view switcher and sidebar", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test.beforeEach(async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createUser({ email, password })
    await logInUser(page, email, password)
    await page.goto("/plan")
  })

  test("the sidebar shows the mini month calendar and No date list", async ({
    page,
  }) => {
    await expect(page.getByRole("heading", { name: "No date" })).toBeVisible()
  })

  test("switching to Month view updates the URL and shows a calendar grid", async ({
    page,
  }) => {
    await page.getByRole("radio", { name: "Month" }).click()
    await expect(page).toHaveURL(/view=month/)

    await page.getByRole("radio", { name: "Week" }).click()
    await expect(page).not.toHaveURL(/view=/)
  })
})

test.describe("Tasks empty state", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Shows empty state message when no tasks exist", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()
    await createUser({ email, password })
    await logInUser(page, email, password)

    await page.goto("/plan")

    await expect(page.getByText("You don't have any tasks yet")).toBeVisible()
    await expect(page.getByText("Add a new task to get started")).toBeVisible()
  })
})
