import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Suspense, useState } from "react"

import { AgentsService, type CheckinQuestionPublic } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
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
    <Card className="border-domain-business">
      <CardContent className="flex flex-col gap-3">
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
              className="rounded-md border bg-background p-3 text-sm"
            />
            <p className="text-xs text-muted-foreground">
              Private. It only becomes a draft you edit and post yourself.
            </p>
            <Button
              type="submit"
              className="min-h-11 self-start"
              disabled={!answer.trim() || save.isPending}
            >
              Save answer
            </Button>
          </form>
        ) : (
          <div className="flex flex-col gap-2">
            <p className="text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">
              {checkin.answer}
            </p>
            <Button
              variant="outline"
              className="min-h-11 self-start"
              onClick={() => setEditing(true)}
            >
              Edit answer
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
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

export function CheckinCard() {
  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-sm font-medium text-muted-foreground">
        Check-in with Mourinho
      </h2>
      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-32 w-full" />}>
          <CheckinContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}
