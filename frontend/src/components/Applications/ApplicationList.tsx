import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useDeferredValue, useState } from "react"

import { AgentsService, type JobApplicationPublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { formatRelativeTime } from "@/lib/format"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"
import { AddApplication } from "./AddApplication"
import {
  APPLICATION_STATUSES,
  type ApplicationStatus,
  responseRateLabel,
  statusClass,
} from "./applicationStatus"

const PAGE_SIZE = 50

function ApplicationStats() {
  const { data, isError } = useQuery({
    queryKey: ["applications", "stats"],
    queryFn: async () => (await AgentsService.applicationStats()).data,
  })
  if (isError) return null
  if (!data) return <Skeleton className="h-6 w-64" />
  return (
    <p className="text-sm text-muted-foreground">
      {data.total} application{data.total === 1 ? "" : "s"} ·{" "}
      {responseRateLabel(data.response_rate)}
    </p>
  )
}

// The overdue colour (docs/design/ui-guidelines.md §6 "Pipeline": "a warning
// line in #B3261A when action is overdue") — reserved for this, never a
// section's own decoration (ADR 0021).
const OVERDUE_COLOUR = "#B3261A"

function FollowupActions({
  application,
}: {
  application: JobApplicationPublic
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [draft, setDraft] = useState<string | null>(null)

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["applications"] })

  const followUp = useMutation({
    mutationFn: () =>
      AgentsService.createFollowupTask({
        path: { application_id: application.id },
      }),
    onSuccess: () => {
      showSuccessToast("Added a follow-up task to Plan")
      invalidate()
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
    onError: handleError.bind(showErrorToast),
  })
  const snooze = useMutation({
    mutationFn: () =>
      AgentsService.snoozeFollowup({
        path: { application_id: application.id },
      }),
    onSuccess: () => {
      showSuccessToast("Snoozed for 3 days")
      invalidate()
    },
    onError: handleError.bind(showErrorToast),
  })
  const draftFollowup = useMutation({
    mutationFn: () =>
      AgentsService.draftFollowup({ path: { application_id: application.id } }),
    onSuccess: ({ data }) => setDraft(data?.draft ?? null),
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div
      className="flex flex-col gap-2 rounded-lg border-l-4 p-3"
      style={{ borderColor: OVERDUE_COLOUR }}
    >
      <p className="text-sm font-medium" style={{ color: OVERDUE_COLOUR }}>
        No reply for over a week
      </p>
      <div className="flex flex-wrap gap-2">
        <LoadingButton
          size="sm"
          loading={followUp.isPending}
          onClick={() => followUp.mutate()}
          className="min-h-11"
        >
          Follow up
        </LoadingButton>
        <LoadingButton
          size="sm"
          variant="outline"
          loading={draftFollowup.isPending}
          onClick={() => draftFollowup.mutate()}
          className="min-h-11"
        >
          Draft follow-up
        </LoadingButton>
        <LoadingButton
          size="sm"
          variant="ghost"
          loading={snooze.isPending}
          onClick={() => snooze.mutate()}
          className="min-h-11"
        >
          Snooze 3 d
        </LoadingButton>
      </div>
      {draft && (
        <p className="rounded-md bg-muted/50 p-3 text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">
          {draft}
        </p>
      )}
    </div>
  )
}

function ApplicationRow({
  application,
}: {
  application: JobApplicationPublic
}) {
  return (
    <li className="flex flex-col gap-2">
      <Link
        to="/work/$applicationId"
        params={{ applicationId: application.id }}
        className="flex min-h-11 flex-col gap-1 rounded-lg border p-3 hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-ring"
        data-testid="application-row"
      >
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium [overflow-wrap:anywhere]">
            {application.role}
          </span>
          <Badge variant="outline" className={statusClass(application.status)}>
            {application.status}
          </Badge>
        </div>
        <span className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
          {application.company} · updated{" "}
          {formatRelativeTime(application.updated_at)}
        </span>
      </Link>
      {application.needs_followup && (
        <FollowupActions application={application} />
      )}
    </li>
  )
}

export function ApplicationList() {
  const [status, setStatus] = useState<ApplicationStatus | null>(null)
  const [company, setCompany] = useState("")
  // Typing doesn't fire a request per keystroke.
  const searched = useDeferredValue(company.trim())
  const query = useQuery({
    queryKey: ["applications", { status, company: searched }],
    queryFn: async () =>
      (
        await AgentsService.readApplications({
          query: {
            status: status ?? undefined,
            company: searched || undefined,
            limit: PAGE_SIZE,
          },
        })
      ).data,
    placeholderData: keepPreviousData,
  })

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ApplicationStats />
        <AddApplication />
      </div>
      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">Filter by status</legend>
        {[null, ...APPLICATION_STATUSES].map((value) => (
          <Button
            key={value ?? "all"}
            type="button"
            size="sm"
            variant={status === value ? "default" : "outline"}
            aria-pressed={status === value}
            className="min-h-11"
            onClick={() => setStatus(value)}
          >
            {value ?? "All"}
          </Button>
        ))}
      </fieldset>
      <div className="flex flex-col gap-1 text-sm">
        <label
          htmlFor="application-company-filter"
          className="text-muted-foreground"
        >
          Company
        </label>
        <Input
          id="application-company-filter"
          value={company}
          maxLength={100}
          placeholder="Filter by company"
          onChange={(event) => setCompany(event.target.value)}
          className="max-w-sm"
        />
      </div>

      {query.isPending ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">
            Couldn't load your applications.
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
        <p className="text-sm text-muted-foreground">
          {status || company
            ? "No applications match these filters."
            : "No applications yet. Track an offer from Florentino, or add one yourself."}
        </p>
      ) : (
        <>
          <ul
            className={cn(
              "flex flex-col gap-2",
              query.isPlaceholderData && "opacity-60",
            )}
          >
            {query.data.data.map((application) => (
              <ApplicationRow key={application.id} application={application} />
            ))}
          </ul>
          {query.data.count > query.data.data.length && (
            <p className="text-xs text-muted-foreground">
              Showing the latest {query.data.data.length} of {query.data.count}
            </p>
          )}
        </>
      )}
    </div>
  )
}
