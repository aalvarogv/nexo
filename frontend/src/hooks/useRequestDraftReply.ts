import { useMutation, useQueryClient } from "@tanstack/react-query"

import { AgentsService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

// Inbox's "Draft a reply" button: queues a local-only LLM job drafted from
// the stored summary (the body never reaches the backend, ADR 0015) —
// still needs an explicit Approve once it comes back (app.agents.pat.
// drafts.request_draft_reply).
export function useRequestDraftReply(mailId: string) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  return useMutation({
    mutationFn: (instruction: string) =>
      AgentsService.requestMailDraftReply({
        path: { mail_id: mailId },
        body: { instruction },
      }),
    onSuccess: (response) => {
      queryClient.setQueryData(
        ["agents", "pat", "mail", "detail", mailId],
        response.data,
      )
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["agents", "pat", "mail"] }),
  })
}
