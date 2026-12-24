import { describe, expect, test } from "bun:test"
import type { AgentRunPublic } from "@/client"
import {
  agentHealthLabel,
  agentHealthState,
  agentOutcome,
  handoffWhat,
  isAgentHealthy,
  runHistoryStates,
} from "./agentHealth"

let nextId = 0
function run(overrides: Partial<AgentRunPublic> = {}): AgentRunPublic {
  nextId += 1
  return {
    id: `run-${nextId}`,
    agent_id: "agent-1",
    trigger: "schedule",
    status: "succeeded",
    started_at: "2026-12-24T09:00:00Z",
    finished_at: "2026-12-24T09:01:00Z",
    error: null,
    summary: null,
    output: null,
    ...overrides,
  }
}

describe("agentHealthState / agentHealthLabel", () => {
  test("error status is failed, regardless of mode", () => {
    expect(agentHealthState({ status: "error", mode: "live" })).toBe("failed")
    expect(agentHealthLabel({ status: "error", mode: "live" })).toBe("Failed")
  })

  test("running status is running", () => {
    expect(agentHealthState({ status: "running", mode: "live" })).toBe(
      "running",
    )
  })

  test("paused status is not-run / Paused", () => {
    expect(agentHealthState({ status: "paused", mode: "live" })).toBe("not-run")
    expect(agentHealthLabel({ status: "paused", mode: "live" })).toBe("Paused")
  })

  test("idle + dry_run is dry-run / Dry run", () => {
    expect(agentHealthState({ status: "idle", mode: "dry_run" })).toBe(
      "dry-run",
    )
    expect(agentHealthLabel({ status: "idle", mode: "dry_run" })).toBe(
      "Dry run",
    )
  })

  test("idle + live is succeeded / Healthy", () => {
    expect(agentHealthState({ status: "idle", mode: "live" })).toBe("succeeded")
    expect(agentHealthLabel({ status: "idle", mode: "live" })).toBe("Healthy")
  })
})

describe("isAgentHealthy", () => {
  test("only error status counts as unhealthy", () => {
    expect(isAgentHealthy({ status: "error", mode: "live" })).toBe(false)
    expect(isAgentHealthy({ status: "paused", mode: "live" })).toBe(true)
    expect(isAgentHealthy({ status: "idle", mode: "dry_run" })).toBe(true)
  })
})

describe("runHistoryStates", () => {
  test("orders oldest first and pads missing history with not-run", () => {
    const runs = [run({ status: "failed" }), run({ status: "succeeded" })]
    expect(runHistoryStates(runs, 4)).toEqual([
      "not-run",
      "not-run",
      "succeeded",
      "failed",
    ])
  })

  test("never invents a dry-run state for a past run", () => {
    const runs = [run({ status: "succeeded" })]
    expect(runHistoryStates(runs, 1)).toEqual(["succeeded"])
  })

  test("truncates to the requested count when there's more history", () => {
    const runs = [run(), run(), run()]
    expect(runHistoryStates(runs, 2)).toHaveLength(2)
  })
})

describe("agentOutcome", () => {
  test("prefers the current step while running", () => {
    const outcome = agentOutcome(
      { current_step: "Fetching mail" },
      run({ status: "running" }),
    )
    expect(outcome).toBe("Currently: Fetching mail")
  })

  test("shows the failed run's error over its summary", () => {
    const outcome = agentOutcome(
      { current_step: null },
      run({ status: "failed", error: "No data since Tuesday", summary: "x" }),
    )
    expect(outcome).toBe("No data since Tuesday")
  })

  test("falls back to the run's summary otherwise", () => {
    const outcome = agentOutcome(
      { current_step: null },
      run({ status: "succeeded", summary: "3 new offers above 70." }),
    )
    expect(outcome).toBe("3 new offers above 70.")
  })

  test("is null with no current step and no run", () => {
    expect(agentOutcome({ current_step: null }, undefined)).toBeNull()
  })
})

describe("handoffWhat", () => {
  test("uses a known humanised label", () => {
    expect(handoffWhat("job_mail", 3)).toBe("3 job emails")
  })

  test("falls back to the raw event type with underscores replaced", () => {
    expect(handoffWhat("weekly_digest", 1)).toBe("1 weekly digest")
  })
})
