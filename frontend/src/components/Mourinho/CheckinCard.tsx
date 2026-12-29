import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Suspense, useState } from "react"

import { AgentsService, type CheckinQuestionPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Button } from "@/components/ui/button"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const ANSWER_MAX_CHARS = 1000
const QUERY_KEY = ["mourinho", "checkin"]

function CheckinForm({ checkin }: { checkin: CheckinQuestionPublic }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [editing, setEditing] = useState(checkin.answer === null)
  const [answer, setAnswer] = useState(checkin.answer ?? "")
  const save = useMutation({
    mutationFn: () =>
      AgentsService.answerCheckin({ body: { answer: answer.trim() } }),
    onSuccess: ({ data }) => {
      // The saved answer is shown at once, without waiting for a refetch.
      if (data) queryClient.setQueryData(QUERY_KEY, data)
      showSuccessToast("Answer saved — Mourinho will use it for a post idea")
      setEditing(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: QUERY_KEY }),
  })

  return (
    <div className="flex flex-col gap-3">
      <p className="font-medium" id="checkin-question">
        {checkin.question}
      </p>
      {editing ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            save.mutate()
          }}
        >
          <textarea
            aria-labelledby="checkin-question"
            value={answer}
            maxLength={ANSWER_MAX_CHARS}
            rows={3}
            onChange={(event) => setAnswer(event.target.value)}
            className="rounded-md border border-white/15 bg-white/10 p-3 text-sm text-white placeholder:text-white/50"
          />
          <p className="text-xs text-white/70">
            Private. It only becomes a draft you edit and post yourself.
          </p>
          <Button
            type="submit"
            className="min-h-11 self-start bg-white text-rd-work-strong hover:bg-white/90"
            disabled={!answer.trim() || save.isPending}
          >
            Save answer
          </Button>
        </form>
      ) : (
        <div className="flex flex-col gap-2">
          <p className="text-sm whitespace-pre-wrap text-white/90 [overflow-wrap:anywhere]">
            {checkin.answer}
          </p>
          <Button
            variant="outline"
            className="min-h-11 self-start border-white/30 bg-transparent text-white hover:bg-white/10"
            onClick={() => setEditing(true)}
          >
            Edit answer
          </Button>
        </div>
      )}
    </div>
  )
}

function CheckinContent() {
  const { data } = useSuspenseQuery({
    queryKey: QUERY_KEY,
    queryFn: async () => (await AgentsService.readCheckin()).data,
  })
  // Keyed by day and saved answer: a new day starts a fresh form.
  return <CheckinForm key={`${data.day}-${data.answer ?? ""}`} checkin={data} />
}

/** Work's one dark section card (ADR 0021) — Mourinho's daily check-in,
 * moved here from Today (docs/design/ui-review-decisions.md "Work"). */
export function CheckinCard({ className }: { className?: string }) {
  return (
    <DarkSectionCard section="work" className={className}>
      <DarkSectionCardHeader title="Check-in with Mourinho" />
      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-32 w-full bg-white/10" />}>
          <CheckinContent />
        </Suspense>
      </QueryErrorCard>
    </DarkSectionCard>
  )
}
