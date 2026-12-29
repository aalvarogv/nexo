import { useQuery } from "@tanstack/react-query"

import type { AgentPublic } from "@/client"
import { AgentsService } from "@/client"
import { useAgentBySlug } from "@/hooks/useAgentBySlug"

// Pat's full config (vip_senders, important_senders, the Telegram alerts
// settings this redesign pass adds) lives on `AgentPublic`, not the
// lightweight `AgentOverviewPublic` the rest of Inbox already uses — same
// query key as the agent detail page, so a visit to either shares one
// cached fetch.
export function usePatAgent(): AgentPublic | undefined {
  const overview = useAgentBySlug("pat")
  const { data } = useQuery({
    queryKey: ["agents", overview?.id ?? "none"],
    queryFn: async () =>
      (
        await AgentsService.readAgent({
          path: { agent_id: overview?.id as string },
        })
      ).data,
    enabled: overview !== undefined,
  })
  return data
}
