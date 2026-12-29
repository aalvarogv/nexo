import { expect, test } from "@playwright/test"
import { createUser } from "./utils/privateApi"
import {
  randomEmail,
  randomPassword,
  randomTaskDescription,
  randomTaskTitle,
} from "./utils/random"
import { logInUser } from "./utils/user"

test("Plan page is accessible and shows correct title", async ({ page }) => {
  await page.goto("/plan")
  await expect(
    page.getByRole("heading", { name: "Plan", exact: true }),
  ).toBeVisible()
  await expect(page.getByText("Create and manage your tasks")).toBeVisible()
})

test("Add Task button is visible", async ({ page }) => {
  await page.goto("/plan")
  await expect(page.getByRole("button", { name: "Add Task" })).toBeVisible()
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
    await page.goto("/plan")
  })

  test("Create a new task successfully", async ({ page }) => {
    const title = randomTaskTitle()
    const description = randomTaskDescription()

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByLabel("Description").fill(description)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Task created successfully")).toBeVisible()
    await expect(page.getByText(title)).toBeVisible()
  })

  test("Create task with only required fields", async ({ page }) => {
    const title = randomTaskTitle()

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByRole("button", { name: "Save" }).click()

    await expect(page.getByText("Task created successfully")).toBeVisible()
    await expect(page.getByText(title)).toBeVisible()
  })

  test("Cancel task creation", async ({ page }) => {
    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill("Test Task")
    await page.getByRole("button", { name: "Cancel" }).click()

    await expect(page.getByRole("dialog")).not.toBeVisible()
  })

  test("Title is required", async ({ page }) => {
    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill("")
    await page.getByLabel("Title").blur()

    await expect(page.getByText("Title is required")).toBeVisible()
  })

  test.describe("Edit, complete and delete", () => {
    let taskTitle: string

    test.beforeEach(async ({ page }) => {
      taskTitle = randomTaskTitle()

      await page.getByRole("button", { name: "Add Task" }).click()
      await page.getByLabel("Title").fill(taskTitle)
      await page.getByRole("button", { name: "Save" }).click()
      await expect(page.getByText("Task created successfully")).toBeVisible()
      await expect(page.getByRole("dialog")).not.toBeVisible()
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
    await page.goto("/plan")
  })

  test("due time is disabled until a due date is chosen", async ({ page }) => {
    await page.getByRole("button", { name: "Add Task" }).click()
    await expect(page.getByLabel("Due time")).toBeDisabled()
    await page.getByLabel("Due date").fill("2026-12-24")
    await expect(page.getByLabel("Due time")).toBeEnabled()
  })

  test("a task with no due date appears under No date", async ({ page }) => {
    const title = randomTaskTitle()
    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

    const group = page.getByTestId("task-group").filter({
      has: page.getByRole("heading", { name: "No date", exact: true }),
    })
    await expect(group.getByText(title)).toBeVisible()
  })

  test("a task due today, with a time, appears under Today with its time", async ({
    page,
  }) => {
    const title = randomTaskTitle()
    const todayIso = new Date().toISOString().slice(0, 10)

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByLabel("Due date").fill(todayIso)
    await page.getByLabel("Due time").fill("18:30")
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

    // A task due today now also shows in the day summary above, so scope
    // to the weekly group section — the two rows are otherwise identical.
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
    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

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
    const todayIso = new Date().toISOString().slice(0, 10)

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByLabel("Due date").fill(todayIso)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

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

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByLabel("Due date").fill(otherDayIso)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

    await page.getByTestId(`week-day-${otherDayIso}`).click()
    await expect(page).toHaveURL(new RegExp(`date=${otherDayIso}`))
    await expect(page.getByTestId("day-summary").getByText(title)).toBeVisible()
  })

  test("the next/previous week arrows move the strip a full week", async ({
    page,
  }) => {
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
    const todayIso = new Date().toISOString().slice(0, 10)
    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(randomTaskTitle())
    await page.getByLabel("Due date").fill(todayIso)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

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
    const title = randomTaskTitle()
    const yesterday = new Date()
    yesterday.setDate(yesterday.getDate() - 1)
    const yesterdayIso = yesterday.toISOString().slice(0, 10)

    await page.getByRole("button", { name: "Add Task" }).click()
    await page.getByLabel("Title").fill(title)
    await page.getByLabel("Due date").fill(yesterdayIso)
    await page.getByRole("button", { name: "Save" }).click()
    await expect(page.getByText("Task created successfully")).toBeVisible()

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
    await page.getByLabel("Quick add a task").fill(title)
    await page.getByLabel("Submit quick add").click()

    await expect(page.getByText("Task created")).toBeVisible()
    await expect(page.getByLabel("Quick add a task")).toHaveValue("")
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

    // Today's instance also shows in the day summary above — scope to the
    // weekly group sections so it isn't counted twice.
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
