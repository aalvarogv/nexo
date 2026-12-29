import { useQuery } from "@tanstack/react-query"

import type { LocalWorkerStatusPublic } from "@/client"
import { AgentsService } from "@/client"

// Only polled while something is actually waiting on it: a cover letter
// stuck "Drafting…" or an agent detail page for one of the agents whose
// own work depends on it (see WORKER_DEPENDENT_SLUGS in
// lib/agentErrorCatalogue.ts) — otherwise it'd just poll forever for
// nothing, every time one of those screens is open.
export function useLocalWorkerStatus(enabled: boolean) {
  return useQuery({
    queryKey: ["agents", "llm-jobs", "status"],
    queryFn: async (): Promise<LocalWorkerStatusPublic | null> =>
      (await AgentsService.readLocalWorkerStatus()).data ?? null,
    enabled,
    refetchInterval: enabled ? 2 * 60 * 1000 : false,
  })
}
