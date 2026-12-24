import { describe, expect, test } from "bun:test"
import { runStateCellClass, runStateDotClass } from "./status-cell"

describe("status-cell", () => {
  test("every run state has a distinct cell class", () => {
    const states = [
      "succeeded",
      "failed",
      "running",
      "dry-run",
      "not-run",
    ] as const
    const classes = states.map(runStateCellClass)
    expect(new Set(classes).size).toBe(states.length)
  })

  test("a dry run is an outline, not a fill, unlike every other state", () => {
    expect(runStateCellClass("dry-run")).toContain("border-dashed")
    expect(runStateCellClass("succeeded")).not.toContain("border-dashed")
  })

  test("only a running dot pulses", () => {
    expect(runStateDotClass("running")).toContain("rd-live")
    expect(runStateDotClass("succeeded")).not.toContain("rd-live")
    expect(runStateDotClass("failed")).not.toContain("rd-live")
  })
})
