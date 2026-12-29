import { describe, expect, test } from "bun:test"

import type { ApprovalPublic, NotificationPublic } from "@/client"
import { groupByAgent } from "@/lib/needsYouGroups"

function approval(overrides: Partial<ApprovalPublic> = {}): ApprovalPublic {
  return {
    id: "approval-1",
    proposed_action_id: "action-1",
    status: "pending",
    requested_at: "2026-06-15T08:00:00",
    resolved_at: null,
    expires_at: "2026-06-16T08:00:00",
    agent_id: "agent-1",
    agent_name: "Pat",
    action_type: "draft_reply",
    payload_summary: "Reply to Acme",
    ...overrides,
  } as ApprovalPublic
}

function notification(
  overrides: Partial<NotificationPublic> = {},
): NotificationPublic {
  return {
    id: "notification-1",
    agent_id: "agent-1",
    run_id: "run-1",
    approval_id: null,
    channel: "in_app",
    body: "Found 2 new offers",
    created_at: "2026-06-15T06:00:00",
    read_at: null,
    ...overrides,
  } as NotificationPublic
}

describe("groupByAgent", () => {
  test("groups approvals and notifications from the same agent together", () => {
    const groups = groupByAgent(
      [approval({ agent_id: "agent-1", agent_name: "Pat" })],
      [notification({ agent_id: "agent-1" })],
      () => "Pat",
    )

    expect(groups).toHaveLength(1)
    expect(groups[0]?.agentName).toBe("Pat")
    expect(groups[0]?.approvals).toHaveLength(1)
    expect(groups[0]?.notifications).toHaveLength(1)
  })

  test("keeps different agents in separate groups, in first-seen order", () => {
    const groups = groupByAgent(
      [approval({ agent_id: "agent-1", agent_name: "Pat" })],
      [
        notification({ id: "n1", agent_id: "agent-2" }),
        notification({ id: "n2", agent_id: "agent-1" }),
      ],
      (agentId) => (agentId === "agent-2" ? "Florentino" : "Pat"),
    )

    expect(groups.map((group) => group.agentName)).toEqual([
      "Pat",
      "Florentino",
    ])
    expect(groups[0]?.notifications).toHaveLength(1)
    expect(groups[1]?.notifications).toHaveLength(1)
  })

  test("returns no groups when there is nothing waiting", () => {
    expect(groupByAgent([], [], () => "Agent")).toEqual([])
  })
})
