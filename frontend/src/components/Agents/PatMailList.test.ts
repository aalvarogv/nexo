import { describe, expect, test } from "bun:test"

import {
  asStrings,
  categoryClass,
  draftLabel,
  reviewLabel,
  routeLabel,
} from "./PatMailList"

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

describe("categoryClass", () => {
  test("falls back to the neutral colour for an unknown category", () => {
    expect(categoryClass("unexpected")).toBe(categoryClass("other"))
  })
})

describe("asStrings", () => {
  test("keeps unique strings and drops anything else", () => {
    expect(asStrings(["a", 1, "a", null, "b"])).toEqual(["a", "b"])
    expect(asStrings("a")).toEqual([])
  })
})

describe("routeLabel and draftLabel", () => {
  test("name the target agent and the draft state", () => {
    expect(routeLabel("casio")).toBe("For Casio")
    expect(routeLabel(null)).toBe(null)
    expect(draftLabel("saved")).toBe("Draft saved in Gmail")
    expect(draftLabel(undefined)).toBe(null)
  })
})
