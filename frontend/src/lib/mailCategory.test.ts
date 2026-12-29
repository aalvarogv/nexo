import { describe, expect, test } from "bun:test"

import {
  canRequestDraft,
  configSenderList,
  draftLabel,
  isPastDate,
  isVipSender,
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

describe("canRequestDraft", () => {
  test("allows requesting one when there is nothing in flight", () => {
    expect(canRequestDraft({ category: "important", draft_status: null })).toBe(
      true,
    )
  })

  test("never offers it for promotions", () => {
    expect(
      canRequestDraft({ category: "promotions", draft_status: null }),
    ).toBe(false)
  })

  test("blocks a second request while one is drafting, pending or approved", () => {
    for (const status of ["drafting", "pending", "approved"]) {
      expect(
        canRequestDraft({ category: "important", draft_status: status }),
      ).toBe(false)
    }
  })

  test("allows a new request once the previous one is settled", () => {
    for (const status of ["saved", "rejected", "expired", "failed"]) {
      expect(
        canRequestDraft({ category: "important", draft_status: status }),
      ).toBe(true)
    }
  })
})

describe("configSenderList", () => {
  test("keeps only strings from the array", () => {
    expect(
      configSenderList(["a@example.com", 1, null, "b@example.com"]),
    ).toEqual(["a@example.com", "b@example.com"])
  })

  test("returns an empty list for anything else", () => {
    expect(configSenderList(undefined)).toEqual([])
    expect(configSenderList("a@example.com")).toEqual([])
  })
})

describe("isVipSender", () => {
  test("matches a full address", () => {
    expect(isVipSender("boss@example.com", new Set(["boss@example.com"]))).toBe(
      true,
    )
  })

  test("matches a whole domain written as @domain", () => {
    expect(isVipSender("anyone@example.com", new Set(["@example.com"]))).toBe(
      true,
    )
  })

  test("does not match an unrelated sender", () => {
    expect(
      isVipSender("stranger@other.com", new Set(["boss@example.com"])),
    ).toBe(false)
  })

  test("is false with no VIP senders configured", () => {
    expect(isVipSender("boss@example.com", new Set())).toBe(false)
  })
})
