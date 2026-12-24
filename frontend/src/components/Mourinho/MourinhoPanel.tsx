import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ExternalLink } from "lucide-react"
import { useState } from "react"

import {
  AgentsService,
  type ContentSlotPublic,
  type ContentSlotUpdate,
} from "@/client"
import { safeHref } from "@/components/Applications/applicationStatus"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { formatWeekday } from "@/lib/format"
import { handleError } from "@/utils"

const DRAFT_MAX_CHARS = 3000

export function slotDayLabel(day: string, time: string): string {
  const date = new Date(`${day}T00:00:00`)
  const weekday = formatWeekday(date)
  return `${weekday} ${day} · ${time}`
}

export function toCount(value: string): number | null {
  if (value.trim() === "") return null
  const n = Number.parseInt(value, 10)
  return Number.isNaN(n) || n < 0 ? null : n
}

function SlotCard({ slot }: { slot: ContentSlotPublic }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [draft, setDraft] = useState(slot.draft ?? "")
  const [url, setUrl] = useState(slot.published_url ?? "")
  const [metrics, setMetrics] = useState({
    impressions: slot.impressions?.toString() ?? "",
    reactions: slot.reactions?.toString() ?? "",
    comments: slot.comments?.toString() ?? "",
  })
  const update = useMutation({
    mutationFn: (body: ContentSlotUpdate) =>
      AgentsService.updateSlot({ path: { slot_id: slot.id }, body }),
    // No remount: only the saved draft is taken from the server's answer,
    // so the link and metrics being typed survive a Mark ready or Skip.
    onSuccess: ({ data }) => {
      if (data) setDraft(data.draft ?? "")
      showSuccessToast("Post updated")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["mourinho", "plan"] }),
  })
  const draftId = `draft-${slot.id}`
  const link = safeHref(slot.published_url)

  return (
    <li
      className="flex flex-col gap-3 rounded-lg border p-3"
      data-testid="slot-card"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{slotDayLabel(slot.day, slot.time)}</span>
        <Badge
          variant="outline"
          className="border-domain-business text-domain-business"
        >
          {slot.format}
        </Badge>
        <Badge variant="secondary">{slot.status}</Badge>
        {slot.draft_status === "pending" && (
          <Badge variant="outline">Drafting a rewrite…</Badge>
        )}
        {slot.draft_status === "enhanced" && (
          <Badge variant="outline">Rewritten by your local model</Badge>
        )}
      </div>
      <p className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
        {slot.topic}
      </p>
      <label htmlFor={draftId} className="text-sm font-medium">
        Draft
      </label>
      <textarea
        id={draftId}
        value={draft}
        maxLength={DRAFT_MAX_CHARS}
        rows={8}
        onChange={(event) => setDraft(event.target.value)}
        className="rounded-md border bg-background p-3 text-sm"
      />
      {slot.issues && slot.issues.length > 0 ? (
        <ul
          className="list-disc pl-5 text-xs text-destructive"
          aria-label="Checks failed"
        >
          {slot.issues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">
          Passes the knowledge-base checks.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          className="min-h-11"
          disabled={update.isPending || draft === (slot.draft ?? "")}
          onClick={() => update.mutate({ draft })}
        >
          Save draft
        </Button>
        <Button
          variant="outline"
          className="min-h-11"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(draft)
              showSuccessToast("Draft copied — paste it into LinkedIn")
            } catch {
              showErrorToast("Couldn't copy: select the text instead")
            }
          }}
        >
          Copy
        </Button>
        {slot.status !== "ready" && slot.status !== "published" && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={update.isPending}
            onClick={() => update.mutate({ draft, status: "ready" })}
          >
            Mark ready
          </Button>
        )}
        {slot.status !== "skipped" && slot.status !== "published" && (
          <Button
            variant="outline"
            className="min-h-11"
            disabled={update.isPending}
            onClick={() => update.mutate({ status: "skipped" })}
          >
            Skip
          </Button>
        )}
      </div>
      <details className="text-sm">
        <summary className="min-h-11 cursor-pointer py-2">
          I posted it — log the link and metrics
        </summary>
        <form
          className="mt-2 grid gap-2 sm:grid-cols-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (url.trim() && !safeHref(url.trim())) {
              showErrorToast("Use a link starting with https://")
              return
            }
            update.mutate({
              status: "published",
              published_url: url.trim() || null,
              impressions: toCount(metrics.impressions),
              reactions: toCount(metrics.reactions),
              comments: toCount(metrics.comments),
            })
          }}
        >
          <div className="flex flex-col gap-1 sm:col-span-2">
            <label htmlFor={`url-${slot.id}`}>Post link</label>
            <Input
              id={`url-${slot.id}`}
              value={url}
              placeholder="https://www.linkedin.com/posts/..."
              onChange={(event) => setUrl(event.target.value)}
            />
          </div>
          {(["impressions", "reactions", "comments"] as const).map((key) => (
            <div key={key} className="flex flex-col gap-1">
              <label htmlFor={`${key}-${slot.id}`} className="capitalize">
                {key}
              </label>
              <Input
                id={`${key}-${slot.id}`}
                inputMode="numeric"
                value={metrics[key]}
                onChange={(event) =>
                  setMetrics({ ...metrics, [key]: event.target.value })
                }
              />
            </div>
          ))}
          <Button
            type="submit"
            className="min-h-11 self-end"
            disabled={update.isPending}
          >
            Save as published
          </Button>
        </form>
      </details>
      {link && (
        <a
          href={link}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center gap-1 self-start text-sm underline"
        >
          View the post
          <ExternalLink className="size-3" aria-hidden />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      )}
    </li>
  )
}

function ContentPlan() {
  const query = useQuery({
    queryKey: ["mourinho", "plan"],
    queryFn: async () => (await AgentsService.readPlan()).data,
  })
  if (query.isPending) return <Skeleton className="h-40 w-full" />
  if (query.isError)
    return (
      <div className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">Couldn't load the plan.</p>
        <Button
          variant="outline"
          className="min-h-11"
          onClick={() => query.refetch()}
        >
          Retry
        </Button>
      </div>
    )
  // No plan yet: the API answers null, which the client may surface as {}.
  if (!query.data?.data)
    return (
      <p className="text-sm text-muted-foreground">
        No plan yet. Mourinho plans next week every Sunday evening (live mode
        only); answer the daily check-in on Today to give it material.
      </p>
    )
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground">
        Week of {query.data.week_start}
      </p>
      <ul className="flex flex-col gap-3">
        {query.data.data.map((slot) => (
          <SlotCard key={slot.id} slot={slot} />
        ))}
      </ul>
    </div>
  )
}

function ReferencePosts() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [text, setText] = useState("")
  const query = useQuery({
    queryKey: ["mourinho", "references"],
    queryFn: async () => (await AgentsService.readReferences()).data,
  })
  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["mourinho", "references"] })
  const add = useMutation({
    mutationFn: () => AgentsService.createReference({ body: { text } }),
    onSuccess: () => {
      showSuccessToast("Reference saved")
      setText("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const remove = useMutation({
    mutationFn: (postId: string) =>
      AgentsService.deleteReference({ path: { post_id: postId } }),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  return (
    <div className="flex flex-col gap-3">
      <label htmlFor="reference-text" className="text-sm font-medium">
        Paste a post you'd like to learn from
      </label>
      <textarea
        id="reference-text"
        value={text}
        maxLength={DRAFT_MAX_CHARS}
        rows={3}
        onChange={(event) => setText(event.target.value)}
        className="rounded-md border bg-background p-3 text-sm"
      />
      <Button
        className="min-h-11 self-start"
        disabled={!text.trim() || add.isPending}
        onClick={() => add.mutate()}
      >
        Save reference
      </Button>
      {query.isPending ? (
        <Skeleton className="h-16 w-full" />
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">
            Couldn't load your references.
          </p>
          <Button
            variant="outline"
            className="min-h-11"
            onClick={() => query.refetch()}
          >
            Retry
          </Button>
        </div>
      ) : query.data.count === 0 ? (
        <p className="text-sm text-muted-foreground">No reference posts yet.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {query.data?.data.map((post) => (
            <li
              key={post.id}
              className="flex flex-col gap-2 rounded-lg border p-3 text-sm"
            >
              <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">
                {post.text}
              </p>
              <Button
                variant="outline"
                className="min-h-11 self-start"
                disabled={remove.isPending}
                onClick={() => remove.mutate(post.id)}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function KnowledgeBase() {
  const { data, isError, refetch } = useQuery({
    queryKey: ["mourinho", "knowledge"],
    queryFn: async () => (await AgentsService.readKnowledge()).data,
    staleTime: Number.POSITIVE_INFINITY,
  })
  if (isError)
    return (
      <div className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">Couldn't load the tips.</p>
        <Button
          variant="outline"
          className="min-h-11"
          onClick={() => refetch()}
        >
          Retry
        </Button>
      </div>
    )
  if (!data) return <Skeleton className="h-24 w-full" />
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {data.map((tip) => (
        <li key={tip.key}>
          <p>{tip.tip}</p>
          {safeHref(tip.source_url) && (
            <a
              href={safeHref(tip.source_url)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center gap-1 text-xs underline"
            >
              {tip.source}
              <ExternalLink className="size-3" aria-hidden />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
        </li>
      ))}
    </ul>
  )
}

export function MourinhoPanel() {
  return (
    <div className="flex flex-col gap-8">
      <p className="text-sm text-muted-foreground">
        Mourinho never posts. Copy a draft, post it on LinkedIn yourself, then
        log the link.
      </p>
      <section aria-labelledby="plan-heading" className="flex flex-col gap-3">
        <h2 id="plan-heading" className="text-lg font-semibold">
          Content plan
        </h2>
        <ContentPlan />
      </section>
      <section
        aria-labelledby="references-heading"
        className="flex flex-col gap-3"
      >
        <h2 id="references-heading" className="text-lg font-semibold">
          Reference posts
        </h2>
        <ReferencePosts />
      </section>
      <section
        aria-labelledby="knowledge-heading"
        className="flex flex-col gap-3"
      >
        <h2 id="knowledge-heading" className="text-lg font-semibold">
          What makes a good post
        </h2>
        <KnowledgeBase />
      </section>
    </div>
  )
}
