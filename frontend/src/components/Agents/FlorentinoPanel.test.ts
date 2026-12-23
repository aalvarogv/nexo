import { describe, expect, test } from "bun:test"

import { explanationOf, toList } from "./FlorentinoPanel"

describe("FlorentinoPanel helpers", () => {
  test("comma lists are trimmed and deduplicated", () => {
    expect(toList(" python, sql ,, python ")).toEqual(["python", "sql"])
    expect(toList("")).toEqual([])
  })

  test("the fit explanation is narrowed, never trusted", () => {
    const offer = {
      fit_explanation: {
        matched: ["python", 3],
        missing: "sql",
        reasons: null,
      },
    }
    expect(explanationOf(offer)).toEqual({
      matched: ["python"],
      missing: [],
      reasons: [],
    })
  })
})
