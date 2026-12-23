import { useQuery } from "@tanstack/react-query"
import { useState } from "react"

import type { MailMessagePublic } from "@/client"
import { AgentsService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { formatRelativeTime } from "@/lib/relativeTime"
import { cn } from "@/lib/utils"

// See docs/design/ui-guidelines.md "Mail list". Category colours reuse the
// domain tokens of the area each category feeds; the badge always carries
// the category name as text, never colour alone.
export const MAIL_CATEGORIES = [
  "important",
  "admin",
  "promotions",
  "jobs",
  "scheduling",
  "travel",
  "other",
] as const

type MailCategory = (typeof MAIL_CATEGORIES)[number]

const categoryClasses: Record<MailCategory, string> = {
  important: "border-domain-mail text-domain-mail",
  admin: "border-domain-money text-domain-money",
  promotions: "border-domain-system text-domain-system",
  jobs: "border-domain-business text-domain-business",
  scheduling: "border-domain-agenda text-domain-agenda",
  travel: "border-domain-weather text-domain-weather",
  other: "border-domain-system text-domain-system",
}

const CONFIDENCE_THRESHOLD = 0.8
const PAGE_SIZE = 50

export function categoryClass(category: string): string {
  return categoryClasses[category as MailCategory] ?? categoryClasses.other
}

// What the owner needs to know about how a message was classified, or
// null when the deterministic rules were confident (nothing to flag).
export function reviewLabel(
  message: Pick<MailMessagePublic, "llm_status" | "confidence">,
): string | null {
  if (message.llm_status === "done") return "Reviewed by local model"
  if (message.confidence >= CONFIDENCE_THRESHOLD) return null
  if (message.llm_status === "failed") return "Low confidence · model failed"
  return "Low confidence · no model review"
}

function MailRow({ message }: { message: MailMessagePublic }) {
  const dates = (message.extracted.dates as string[] | undefined) ?? []
  const tasks = (message.extracted.tasks as string[] | undefined) ?? []
  const review = reviewLabel(message)
  return (
    <li
      className="flex flex-col gap-2 rounded-lg border p-3"
      data-testid="mail-row"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="min-w-0 truncate text-sm font-medium">
          {message.sender}
        </span>
        <span className="text-xs text-muted-foreground">
          {formatRelativeTime(message.received_at)}
        </span>
      </div>
      <p className="text-sm">{message.summary}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Badge
          variant="outline"
          className={cn("capitalize", categoryClass(message.category))}
        >
          {message.category}
        </Badge>
        {review && <Badge variant="secondary">{review}</Badge>}
        {dates.map((date) => (
          <Badge key={date} variant="outline">
            {date}
          </Badge>
        ))}
      </div>
      {tasks.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-muted-foreground">
          {tasks.map((task) => (
            <li key={task}>{task}</li>
          ))}
        </ul>
      )}
    </li>
  )
}

export function PatMailList() {
  const [category, setCategory] = useState<MailCategory | null>(null)
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["agents", "pat", "mail", category],
    queryFn: async () =>
      (
        await AgentsService.readMail({
          query: { category: category ?? undefined, limit: PAGE_SIZE },
        })
      ).data,
  })

  return (
    <section className="flex flex-col gap-3" aria-labelledby="pat-mail-heading">
      <h2
        id="pat-mail-heading"
        className="text-sm font-medium text-muted-foreground"
      >
        Classified mail
      </h2>
      <fieldset className="flex min-w-0 gap-2 overflow-x-auto border-0 p-0 pb-1">
        <legend className="sr-only">Filter by category</legend>
        {[null, ...MAIL_CATEGORIES].map((value) => (
          <Button
            key={value ?? "all"}
            size="sm"
            variant={category === value ? "default" : "outline"}
            aria-pressed={category === value}
            className="min-h-11 shrink-0 capitalize"
            onClick={() => setCategory(value)}
          >
            {value ?? "All"}
          </Button>
        ))}
      </fieldset>
      {isPending ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <span>Couldn't load mail.</span>
          <Button size="sm" variant="outline" onClick={() => refetch()}>
            Retry
          </Button>
        </div>
      ) : data.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {category ? `No ${category} mail.` : "No mail stored yet."}
        </p>
      ) : (
        <>
          <ul className="flex flex-col gap-2">
            {data.data.map((message) => (
              <MailRow key={message.id} message={message} />
            ))}
          </ul>
          {data.count > data.data.length && (
            <p className="text-xs text-muted-foreground">
              Showing the latest {data.data.length} of {data.count}.
            </p>
          )}
        </>
      )}
    </section>
  )
}
