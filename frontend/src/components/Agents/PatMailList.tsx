import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"

import type { AgentPublic, MailMessagePublic } from "@/client"
import { AgentsService } from "@/client"
import { toList } from "@/components/Agents/FlorentinoPanel"
import { ExtractedItemActions } from "@/components/Inbox/ExtractedItemActions"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useBuiltAgentSlugs } from "@/hooks/useAgentBySlug"
import useCustomToast from "@/hooks/useCustomToast"
import { formatRelativeTime, formatShortDate } from "@/lib/format"
import {
  DATE_KIND_LABELS,
  draftLabel,
  isPastDate,
  looksLikeItShouldHaveADraft,
  MAIL_CATEGORIES,
  type MailCategory,
  normaliseExtractedDates,
  normaliseExtractedTasks,
  reviewLabel,
  routeLabel,
} from "@/lib/mailCategory"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

const ACTIONABLE_DATE_KINDS = new Set(["deadline", "event", "payment_due"])

// Category colours reuse the domain tokens of the area each category
// feeds; the badge always carries the category name as text, never
// colour alone.

const categoryClasses: Record<MailCategory, string> = {
  important: "border-domain-mail text-domain-mail",
  admin: "border-domain-money text-domain-money",
  promotions: "border-domain-system text-domain-system",
  jobs: "border-domain-business text-domain-business",
  scheduling: "border-domain-agenda text-domain-agenda",
  travel: "border-domain-weather text-domain-weather",
  other: "border-domain-system text-domain-system",
}

const PAGE_SIZE = 50

export function categoryClass(category: string): string {
  return categoryClasses[category as MailCategory] ?? categoryClasses.other
}

function DraftBadge({ message }: { message: MailMessagePublic }) {
  const label = draftLabel(message.draft_status)
  if (!label) return null
  if (message.draft_status === "pending" && message.draft_approval_id) {
    return (
      <Link
        to="/agents/approvals"
        search={{ approval: message.draft_approval_id }}
        aria-label={`${label} — review, mail from ${message.sender}`}
        className="inline-flex min-h-11 items-center self-start text-xs font-medium underline underline-offset-4"
      >
        {label} — review
      </Link>
    )
  }
  return <Badge variant="secondary">{label}</Badge>
}

function MailRow({ message }: { message: MailMessagePublic }) {
  const builtAgentSlugs = useBuiltAgentSlugs()
  const today = new Date()
  const dates = normaliseExtractedDates(message.extracted.dates)
  const tasks = normaliseExtractedTasks(message.extracted.tasks)
  const review = reviewLabel(message)
  const route = routeLabel(message.routed_to, builtAgentSlugs)
  const draftPending =
    !message.draft_status && looksLikeItShouldHaveADraft(message)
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
      {message.subject && (
        <p className="truncate text-sm font-medium [overflow-wrap:anywhere]">
          {message.subject}
        </p>
      )}
      <p className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
        {message.summary}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Badge
          variant="outline"
          className={cn("capitalize", categoryClass(message.category))}
        >
          {message.category}
        </Badge>
        {review && <Badge variant="secondary">{review}</Badge>}
        {route && <Badge variant="outline">{route}</Badge>}
      </div>
      {(dates.length > 0 || tasks.length > 0) && (
        <ul className="flex flex-col gap-2">
          {dates.map((item, index) => {
            const past = isPastDate(item.date, today)
            const actionable = !past && ACTIONABLE_DATE_KINDS.has(item.kind)
            return (
              <li
                key={`date-${item.date}-${index}`}
                className="flex flex-col gap-1.5 text-sm [overflow-wrap:anywhere]"
              >
                <span className="font-medium">
                  {DATE_KIND_LABELS[item.kind]} · {formatShortDate(item.date)}
                  {past && " (past)"} — {item.label}
                </span>
                {actionable && (
                  <ExtractedItemActions
                    mailId={message.id}
                    group="dates"
                    index={index}
                    status={item.status}
                    defaultTitle={item.label}
                    defaultDueDate={item.date}
                    itemLabel={item.label}
                    taskId={item.taskId}
                    taskDueDate={item.taskDueDate}
                  />
                )}
              </li>
            )
          })}
          {tasks.map((item, index) => (
            <li
              key={`task-${index}`}
              className="flex flex-col gap-1.5 text-sm [overflow-wrap:anywhere]"
            >
              <span className="font-medium">{item.text}</span>
              <ExtractedItemActions
                mailId={message.id}
                group="tasks"
                index={index}
                status={item.status}
                defaultTitle={item.text}
                itemLabel={item.text}
                taskId={item.taskId}
                taskDueDate={item.taskDueDate}
              />
            </li>
          ))}
        </ul>
      )}
      <DraftBadge message={message} />
      {draftPending && (
        <Badge variant="secondary">
          Draft pending: waiting for your local worker
        </Badge>
      )}
    </li>
  )
}

// Keyed by the saved value so a background refetch never resets what the
// owner is typing; saving remounts with the result (same pattern as
// Florentino's ProfileForm).
function ImportantSendersForm({ agent }: { agent: AgentPublic }) {
  const senders = Array.isArray(agent.config.important_senders)
    ? (agent.config.important_senders as unknown[]).filter(
        (s): s is string => typeof s === "string",
      )
    : []
  return (
    <ImportantSendersFields
      key={senders.join(",")}
      agent={agent}
      senders={senders}
    />
  )
}

function ImportantSendersFields({
  agent,
  senders,
}: {
  agent: AgentPublic
  senders: string[]
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [value, setValue] = useState(senders.join(", "))
  const save = useMutation({
    mutationFn: (important_senders: string[]) =>
      AgentsService.updateAgent({
        path: { agent_id: agent.id },
        body: { config: { ...agent.config, important_senders } },
      }),
    onSuccess: () => showSuccessToast("Important senders saved"),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["agents", agent.id] }),
  })

  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate(toList(value))
      }}
    >
      <label htmlFor="pat-important-senders" className="text-sm font-medium">
        Important senders
      </label>
      <p className="text-xs text-muted-foreground">
        Mail from one of these addresses is always marked "important", whatever
        else is in it.
      </p>
      <Input
        id="pat-important-senders"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="e.g. boss@example.com, partner@example.com"
      />
      <Button
        type="submit"
        className="min-h-11 self-start"
        disabled={save.isPending}
      >
        Save
      </Button>
    </form>
  )
}

export function PatMailList({ agent }: { agent: AgentPublic }) {
  const [category, setCategory] = useState<MailCategory | null>(null)
  const { data, isError, refetch } = useQuery({
    queryKey: ["agents", "pat", "mail", category],
    queryFn: async () =>
      (
        await AgentsService.readMail({
          query: { category: category ?? undefined, limit: PAGE_SIZE },
        })
      ).data,
    // Keep the current list on screen while another category loads.
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <section
        className="flex flex-col gap-3"
        aria-labelledby="pat-settings-heading"
      >
        <h2
          id="pat-settings-heading"
          className="text-sm font-medium text-muted-foreground"
        >
          Settings
        </h2>
        <ImportantSendersForm agent={agent} />
      </section>
      <section
        className="flex flex-col gap-3"
        aria-labelledby="pat-mail-heading"
      >
        <h2
          id="pat-mail-heading"
          className="text-sm font-medium text-muted-foreground"
        >
          Classified mail
        </h2>
        <fieldset className="-m-1 flex min-w-0 gap-2 overflow-x-auto border-0 p-1">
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
        {data === undefined && isError ? (
          <div className="flex items-center gap-3 text-sm text-muted-foreground">
            <span>Couldn't load mail.</span>
            <Button
              size="sm"
              variant="outline"
              className="min-h-11"
              onClick={() => refetch()}
            >
              Retry
            </Button>
          </div>
        ) : data === undefined ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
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
    </>
  )
}
