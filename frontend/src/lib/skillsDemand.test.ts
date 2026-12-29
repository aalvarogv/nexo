import { describe, expect, test } from "bun:test"

import { skillShare } from "./skillsDemand"

describe("skillShare", () => {
  test("falls back to a raw count below the reliability threshold", () => {
    expect(skillShare(1, 1)).toBe("1 of 1 tracked offer")
    expect(skillShare(2, 1)).toBe("1 of 2 tracked offers")
    expect(skillShare(9, 9)).toBe("9 of 9 tracked offers")
  })

  test("shows a percentage once there are enough tracked offers", () => {
    expect(skillShare(10, 10)).toBe("100% of offers")
    expect(skillShare(20, 5)).toBe("25% of offers")
  })
})
