import { describe, expect, test } from "bun:test"

import { categoryClass } from "./PatMailList"

describe("categoryClass", () => {
  test("falls back to the neutral colour for an unknown category", () => {
    expect(categoryClass("unexpected")).toBe(categoryClass("other"))
  })
})
