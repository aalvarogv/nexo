import { AgentsService } from "@/client"

// Shared with Today's Overnight card, so both consume one request.
export const NOTIFICATIONS_QUERY_KEY = ["agents", "notifications"] as const

export function notificationsQueryOptions() {
  return {
    queryKey: NOTIFICATIONS_QUERY_KEY,
    queryFn: async () =>
      (await AgentsService.readNotifications({ query: { limit: 10 } })).data,
    refetchInterval: 60_000,
  }
}
