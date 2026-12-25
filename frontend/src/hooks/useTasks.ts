import { TasksService } from "@/client"

// Shared between Today's hero and plan cards (same queryKey as the Plan
// screen's own definition, so TanStack Query still dedupes the request).
export function getTasksQueryOptions() {
  return {
    queryFn: async () =>
      (await TasksService.readTasks({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["tasks"],
  }
}
