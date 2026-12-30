import { describe, expect, test } from "bun:test"

import { nowLineLeft } from "./TodaysTimeline"

describe("nowLineLeft", () => {
  test("scales the percentage to the bar track, not the whole row", () => {
    // Not "calc(92px + 12px + 50%)" — that used 50% of the whole row
    // (label column included), drifting right of where a run ending
    // "now" renders in its own narrower track.
    expect(nowLineLeft(50)).toBe("calc(104px + (100% - 104px) * 0.5)")
  })

  test("sits at the track's start at midnight and its end just before it", () => {
    expect(nowLineLeft(0)).toBe("calc(104px + (100% - 104px) * 0)")
    expect(nowLineLeft(100)).toBe("calc(104px + (100% - 104px) * 1)")
  })
})
