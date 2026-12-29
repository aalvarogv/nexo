import { describe, expect, test } from "bun:test"

import {
  draftLabel,
  isPastDate,
  looksLikeItShouldHaveADraft,
  normaliseExtractedDates,
  normaliseExtractedTasks,
  reviewLabel,
  routeLabel,
} from "./mailCategory"

describe("reviewLabel", () => {
  test("flags nothing when the rules were confident", () => {
    expect(reviewLabel({ llm_status: "not_needed", confidence: 0.95 })).toBe(
      null,
    )
  })

  test("says when the local model reviewed the message", () => {
    expect(reviewLabel({ llm_status: "done", confidence: 0.6 })).toBe(
      "Reviewed by local model",
    )
  })

  test("distinguishes a failed review from no review", () => {
    expect(reviewLabel({ llm_status: "failed", confidence: 0.4 })).toContain(
      "model failed",
    )
    expect(reviewLabel({ llm_status: "skipped", confidence: 0.4 })).toContain(
      "no model review",
    )
  })
})

describe("normaliseExtractedTasks", () => {
  test("wraps an old bare-string task as a pending item", () => {
    expect(normaliseExtractedTasks(["Reply to Ana"])).toEqual([
      {
        text: "Reply to Ana",
        status: "pending",
        taskId: null,
        taskDueDate: null,
      },
    ])
  })

  test("keeps a new-shape task's own status, task id and due date", () => {
    expect(
      normaliseExtractedTasks([
        {
          text: "Pay the invoice",
          status: "added",
          task_id: "t-1",
          task_due_date: "2027-02-01",
        },
      ]),
    ).toEqual([
      {
        text: "Pay the invoice",
        status: "added",
        taskId: "t-1",
        taskDueDate: "2027-02-01",
      },
    ])
  })

  test("drops anything that isn't a usable task", () => {
    expect(normaliseExtractedTasks(["", 1, null, {}])).toEqual([])
    expect(normaliseExtractedTasks("not an array")).toEqual([])
  })
})

describe("normaliseExtractedDates", () => {
  test("wraps an old bare ISO date as a pending, unkinded item", () => {
    expect(normaliseExtractedDates(["2027-01-20"])).toEqual([
      {
        date: "2027-01-20",
        kind: "mentioned",
        label: "2027-01-20",
        status: "pending",
        taskId: null,
        taskDueDate: null,
      },
    ])
  })

  test("keeps a new-shape date's kind, label, status, task id and task due date", () => {
    expect(
      normaliseExtractedDates([
        {
          date: "2027-02-01",
          kind: "deadline",
          label: "Reply by 2027-02-01",
          status: "added",
          task_id: "t-2",
          task_due_date: "2027-02-01",
        },
      ]),
    ).toEqual([
      {
        date: "2027-02-01",
        kind: "deadline",
        label: "Reply by 2027-02-01",
        status: "added",
        taskId: "t-2",
        taskDueDate: "2027-02-01",
      },
    ])
  })

  test("falls back to 'mentioned' for an unknown kind", () => {
    expect(
      normaliseExtractedDates([{ date: "2027-02-01", kind: "bogus" }]),
    ).toEqual([
      {
        date: "2027-02-01",
        kind: "mentioned",
        label: "2027-02-01",
        status: "pending",
        taskId: null,
        taskDueDate: null,
      },
    ])
  })
})

describe("isPastDate", () => {
  test("a date before today is past; today and later are not", () => {
    const today = new Date("2027-01-10T00:00:00Z")
    expect(isPastDate("2027-01-09", today)).toBe(true)
    expect(isPastDate("2027-01-10", today)).toBe(false)
    expect(isPastDate("2027-01-11", today)).toBe(false)
  })
})

describe("routeLabel", () => {
  test("names a built agent as the recipient", () => {
    expect(routeLabel("florentino", new Set(["florentino"]))).toBe(
      "For Florentino",
    )
  })

  test("says a message is held for an agent that isn't built yet", () => {
    expect(routeLabel("casio", new Set(["florentino"]))).toBe(
      "Held for Casio (not built yet)",
    )
  })

  test("is null when nothing was routed", () => {
    expect(routeLabel(null, new Set())).toBe(null)
  })
})

describe("draftLabel", () => {
  test("names the draft state", () => {
    expect(draftLabel("saved")).toBe("Draft saved in Gmail")
    expect(draftLabel(undefined)).toBe(null)
  })
})

describe("looksLikeItShouldHaveADraft", () => {
  test("flags an important, personal message with no draft at all", () => {
    expect(
      looksLikeItShouldHaveADraft({
        category: "important",
        sender: "ana@example.org",
        draft_status: null,
      }),
    ).toBe(true)
  })

  test("never flags a message that already has a draft, any status", () => {
    expect(
      looksLikeItShouldHaveADraft({
        category: "scheduling",
        sender: "ana@example.org",
        draft_status: "rejected",
      }),
    ).toBe(false)
  })

  test("never flags a category Pat never drafts a reply for", () => {
    expect(
      looksLikeItShouldHaveADraft({
        category: "promotions",
        sender: "ana@example.org",
        draft_status: null,
      }),
    ).toBe(false)
  })

  test("never flags a bulk sender", () => {
    expect(
      looksLikeItShouldHaveADraft({
        category: "important",
        sender: "No Reply <no-reply@example.org>",
        draft_status: null,
      }),
    ).toBe(false)
  })
})
