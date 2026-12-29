import type { ApprovalPublic, NotificationPublic } from "@/client"

export interface AgentGroup {
  agentId: string
  agentName: string
  approvals: ApprovalPublic[]
  notifications: NotificationPublic[]
}

/**
 * Groups pending approvals and recent notifications by agent for Today's
 * "Needs you" strip, preserving first-seen order (docs/design/
 * ui-review-decisions.md "Today"). `nameFor` resolves a notification's
 * agent name, since `NotificationPublic` only carries `agent_id`.
 */
export function groupByAgent(
  approvals: ApprovalPublic[],
  notifications: NotificationPublic[],
  nameFor: (agentId: string) => string,
): AgentGroup[] {
  const groups = new Map<string, AgentGroup>()
  function groupFor(agentId: string, name: string): AgentGroup {
    let group = groups.get(agentId)
    if (!group) {
      group = { agentId, agentName: name, approvals: [], notifications: [] }
      groups.set(agentId, group)
    }
    return group
  }
  for (const approval of approvals) {
    groupFor(approval.agent_id, approval.agent_name).approvals.push(approval)
  }
  for (const notification of notifications) {
    groupFor(
      notification.agent_id,
      nameFor(notification.agent_id),
    ).notifications.push(notification)
  }
  return [...groups.values()]
}
