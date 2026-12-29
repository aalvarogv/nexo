import { describe, expect, test } from "bun:test"
import {
  dependsOnLocalWorker,
  failureSummary,
  hasSchedule,
  nextStepMessage,
  workerWaitingMessage,
} from "./agentErrorCatalogue"

describe("failureSummary", () => {
  test("uses the catalogue text for a known error_type", () => {
    expect(
      failureSummary({
        error_type: "rate_limited",
        error: "Open-Meteo returned 429",
      }),
    ).toBe("Hit a rate limit calling an external service.")
  })

  test("falls back to the run's own (already-sanitised) error for an unknown error_type", () => {
    expect(
      failureSummary({
        error_type: null,
        error: "ValueError — see server logs",
      }),
    ).toBe("ValueError — see server logs")
  })

  test("falls back to a generic line when there's no error_type and no error at all", () => {
    expect(failureSummary({ error_type: null, error: null })).toBe(
      "Failed for an unknown reason.",
    )
  })
})

describe("nextStepMessage", () => {
  test("a retryable failure wins over everything else", () => {
    const message = nextStepMessage({
      run: { retryable: true, retry_after_seconds: 120 },
      hasPendingApproval: true,
      hasSchedule: true,
    })
    expect(message).toBe("Retrying automatically in about 2m 00s.")
  })

  test("retryable with no retry_after_seconds hint falls back to the schedule", () => {
    const message = nextStepMessage({
      run: { retryable: true, retry_after_seconds: null },
      hasPendingApproval: false,
      hasSchedule: false,
    })
    expect(message).toBe("Retrying automatically at its next scheduled run.")
  })

  test("retry_after_seconds of 0 (retry immediately) is not treated as missing", () => {
    const message = nextStepMessage({
      run: { retryable: true, retry_after_seconds: 0 },
      hasPendingApproval: false,
      hasSchedule: false,
    })
    expect(message).toBe("Retrying automatically in about 0s.")
  })

  test("a pending approval wins over the schedule", () => {
    const message = nextStepMessage({
      run: { retryable: false, retry_after_seconds: null },
      hasPendingApproval: true,
      hasSchedule: true,
    })
    expect(message).toBe("Waiting for you to approve a pending action.")
  })

  test("a known next_run_at is used over the generic schedule line", () => {
    const nextRunAt = new Date(Date.now() + 60 * 60 * 1000).toISOString()
    const message = nextStepMessage({
      run: { retryable: false, retry_after_seconds: null },
      hasPendingApproval: false,
      hasSchedule: true,
      nextRunAt,
    })
    expect(message.startsWith("Will run again in")).toBe(true)
  })

  test("a schedule with no known next_run_at falls back to the generic line", () => {
    const message = nextStepMessage({
      run: { retryable: false, retry_after_seconds: null },
      hasPendingApproval: false,
      hasSchedule: true,
    })
    expect(message).toBe("Will run again at its next scheduled time.")
  })

  test("a manual-only agent with nothing pending says to run it again", () => {
    const message = nextStepMessage({
      run: { retryable: false, retry_after_seconds: null },
      hasPendingApproval: false,
      hasSchedule: false,
    })
    expect(message).toBe("Run it again when you're ready.")
  })
})

describe("workerWaitingMessage", () => {
  test("formats the pending-since time", () => {
    const pendingSince = new Date(2026, 11, 24, 14, 32).toISOString()
    expect(workerWaitingMessage(pendingSince)).toBe(
      "Waiting for your local worker since 14:32",
    )
  })
})

describe("dependsOnLocalWorker", () => {
  test("only pat, florentino and mourinho depend on it", () => {
    expect(dependsOnLocalWorker("pat")).toBe(true)
    expect(dependsOnLocalWorker("florentino")).toBe(true)
    expect(dependsOnLocalWorker("mourinho")).toBe(true)
    expect(dependsOnLocalWorker("meteo")).toBe(false)
  })
})

describe("hasSchedule", () => {
  test("true when the agent has a schedule, false when null", () => {
    expect(hasSchedule({ schedule: { daily_at: "09:00" } })).toBe(true)
    expect(hasSchedule({ schedule: null })).toBe(false)
  })
})
