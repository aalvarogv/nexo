import { describe, expect, test } from "bun:test"
import { runStateDotClass } from "./status-cell"

describe("status-cell", () => {
  test("only a running dot pulses", () => {
    expect(runStateDotClass("running")).toContain("rd-live")
    expect(runStateDotClass("succeeded")).not.toContain("rd-live")
    expect(runStateDotClass("failed")).not.toContain("rd-live")
  })

  test("a dry run is an outline, not a fill, unlike every other state", () => {
    expect(runStateDotClass("dry-run")).toContain("border-dashed")
    expect(runStateDotClass("succeeded")).not.toContain("border-dashed")
  })
})
