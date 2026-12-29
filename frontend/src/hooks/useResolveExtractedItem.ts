import { useMutation, useQueryClient } from "@tanstack/react-query"

import { AgentsService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface ResolveExtractedItemInput {
  group: "tasks" | "dates"
  index: number
  action: "add_to_plan" | "dismiss"
  title?: string
  dueDate?: string
}

// "Add to Plan" / "Dismiss" on one task or date Pat extracted from an
// e-mail — every item the Inbox shows is actionable, never a dead button
// (docs/agents/pat.md "Actions and autonomy"). Shared by the Inbox's own
// mail preview and Pat's agent-detail mail list.
export function useResolveExtractedItem(mailId: string) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  return useMutation({
    mutationFn: (input: ResolveExtractedItemInput) =>
      AgentsService.actOnExtractedItem({
        path: { mail_id: mailId, group: input.group, index: input.index },
        body: {
          action: input.action,
          title: input.title,
          due_date: input.dueDate,
        },
      }),
    onSuccess: (response, variables) => {
      // The Inbox's own detail pane queries by id under this key; writing
      // the fresh row here means it updates instantly, with no flash of
      // the now-stale "pending" state while the list queries refetch.
      queryClient.setQueryData(
        ["agents", "pat", "mail", "detail", mailId],
        response.data,
      )
      if (variables.action === "add_to_plan") showSuccessToast("Added to Plan")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["agents", "pat", "mail"] })
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
  })
}
