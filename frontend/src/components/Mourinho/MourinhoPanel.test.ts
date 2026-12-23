import { describe, expect, test } from "bun:test"

import { toCount } from "./MourinhoPanel"

describe("MourinhoPanel helpers", () => {
  test("metric inputs become counts or nothing", () => {
    expect(toCount("120")).toBe(120)
    expect(toCount("")).toBeNull()
    expect(toCount("-3")).toBeNull()
    expect(toCount("abc")).toBeNull()
  })
})
