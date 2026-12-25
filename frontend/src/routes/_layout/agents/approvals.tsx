import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { X } from "lucide-react"
import { Suspense, useEffect, useRef, useState } from "react"
import { z } from "zod"

import type { ApprovalPublic } from "@/client"
import { AgentsService } from "@/client"
import { ApprovalPayloadEditor } from "@/components/Agents/ApprovalPayloadEditor"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import { useNow } from "@/hooks/useNow"
import { APPROVALS_QUERY_KEY } from "@/hooks/usePendingApprovals"
import {
  formatDateWithYear,
  formatDuration,
  formatRelativeTime,
  formatTime,
} from "@/lib/format"
import {
  errorsFromServer,
  fieldsFromSchema,
  type ServerErrors,
  samePayload,
} from "@/lib/payloadSchema"
import { cn } from "@/lib/utils"
import { getApiError, handleError } from "@/utils"

// `agent` filters the inbox to one agent (linked from its detail page);
// `approval` highlights one row (linked from its notification).
const searchSchema = z.object({
  agent: z.string().uuid().optional().catch(undefined),
  approval: z.string().uuid().optional().catch(undefined),
})

const PENDING_REFETCH_MS = 60_000
// At zero, wait a moment before asking the server (its own clock decides),
// and give up after a few tries — the regular poll is the fallback.
const ZERO_REFETCH_DELAY_MS = 1500
const MAX_ZERO_REFETCHES = 3
const HEADING_ID = "approvals-heading"

function approvalsQueryOptions(agentId: string | undefined) {
  return {
    queryKey: [...APPROVALS_QUERY_KEY, "inbox", { agentId }],
    queryFn: async () =>
      (
        await AgentsService.readApprovals({
          query: agentId ? { agent_id: agentId } : undefined,
        })
      ).data,
  }
}

function rowElementId(approvalId: string): string {
  return `approval-row-${approvalId}`
}

/**
 * Seconds left on a pending approval, counted down from the server's own
 * `seconds_remaining` as of the moment the data was fetched — never from
 * the device clock against `expires_at`, so a skewed clock can't misreport
 * expiry. The server stays the authority: at zero the UI refetches.
 */
function secondsLeft(
  approval: ApprovalPublic,
  fetchedAt: number,
  now: Date,
): number | null {
  if (approval.seconds_remaining == null) return null
  // Clamped: a `now` older than the fetch (the ticker lags a refetch by up
  // to one interval) must not count the timer back up.
  const elapsed = Math.max(0, Math.floor((now.getTime() - fetchedAt) / 1000))
  return Math.max(0, approval.seconds_remaining - elapsed)
}

function statusBadgeVariant(
  status: string,
): "secondary" | "destructive" | "outline" {
  if (status === "rejected" || status === "expired" || status === "failed")
    return "destructive"
  if (status === "approved") return "secondary"
  return "outline"
}

function PayloadPreview({
  label,
  payload,
}: {
  label: string
  payload: Record<string, unknown> | null | undefined
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <pre className="overflow-x-auto rounded-md bg-muted/40 p-2 text-xs">
        {payload == null ? "Unknown" : JSON.stringify(payload, null, 2)}
      </pre>
    </div>
  )
}

type Tab = "pending" | "history"

type DecideInput = {
  decision: "approved" | "rejected"
  editedPayload?: Record<string, unknown>
}

function ApprovalRow({
  approval,
  highlighted,
  remaining,
}: {
  approval: ApprovalPublic
  highlighted: boolean
  remaining: number | null
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [editing, setEditing] = useState(false)
  const [serverErrors, setServerErrors] = useState<ServerErrors | null>(null)
  // Bumped once per server rejection: the editor moves focus on a new
  // rejection, not whenever the errors object changes (it shrinks as the
  // owner edits fields).
  const [rejection, setRejection] = useState(0)
  const editButtonRef = useRef<HTMLButtonElement>(null)
  const wasEditing = useRef(false)

  const isPending = approval.status === "pending"
  const schemaFieldNames = (
    fieldsFromSchema(approval.payload_schema) ?? []
  ).map((field) => field.name)

  // When the editor closes, hand focus back to the Edit button it replaced.
  useEffect(() => {
    if (wasEditing.current && !editing) editButtonRef.current?.focus()
    wasEditing.current = editing
  }, [editing])

  const decide = useMutation({
    mutationFn: ({ decision, editedPayload }: DecideInput) =>
      AgentsService.decideApprovalNow({
        path: { approval_id: approval.id },
        body: { decision, edited_payload: editedPayload },
      }),
    onMutate: () => setServerErrors(null),
    onSuccess: async () => {
      showSuccessToast("Approval updated")
      setEditing(false)
      await queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
      // The row has moved to History (unmounting what had focus): land
      // on the page heading rather than on nothing.
      document.getElementById(HEADING_ID)?.focus()
    },
    onError: (err: Error) => {
      const { status, detail } = getApiError(err)
      if (editing && status === 422) {
        const mapped = errorsFromServer(detail, schemaFieldNames)
        if (mapped) {
          setServerErrors(mapped)
          setRejection((n) => n + 1)
          return
        }
      }
      handleError.call(showErrorToast, err)
      if (status === 409) {
        // Decided elsewhere, expired, or failed: show what really happened.
        setEditing(false)
        void queryClient
          .invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
          .then(() => document.getElementById(HEADING_ID)?.focus())
      }
    },
  })

  function approveWithEdits(editedPayload: Record<string, unknown>) {
    // Only an actual change is sent as an edit, so the audit trail never
    // records an "edit" that changed nothing.
    decide.mutate({
      decision: "approved",
      editedPayload: samePayload(editedPayload, approval.payload)
        ? undefined
        : editedPayload,
    })
  }

  return (
    <li
      id={rowElementId(approval.id)}
      data-testid={`approval-${approval.id}`}
      aria-current={highlighted ? "true" : undefined}
      className={cn(
        "flex flex-col gap-2 rounded-lg border p-3",
        highlighted && "ring-2 ring-primary",
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-col">
          <span className="text-sm font-medium">{approval.agent_name}</span>
          <span className="text-xs text-muted-foreground">
            {approval.action_type}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          {highlighted && <Badge variant="outline">from notification</Badge>}
          {approval.edited_payload && <Badge variant="outline">edited</Badge>}
          <Badge variant={statusBadgeVariant(approval.status)}>
            {approval.status}
          </Badge>
        </div>
      </div>
      {approval.payload_summary && (
        <p className="text-sm">{approval.payload_summary}</p>
      )}
      {approval.status === "failed" && approval.error && (
        <p className="text-sm text-destructive">
          The action failed: {approval.error}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>Requested {formatRelativeTime(approval.requested_at)}</span>
        {isPending && remaining !== null ? (
          <time
            dateTime={approval.expires_at}
            title={`${formatDateWithYear(approval.expires_at)}, ${formatTime(approval.expires_at)}`}
            className="tabular-nums"
          >
            {remaining > 0
              ? `Expires in ${formatDuration(remaining)}`
              : "Expiring…"}
          </time>
        ) : (
          approval.resolved_at && (
            <span>
              {approval.status === "expired" ? "Expired" : "Resolved"}{" "}
              {formatRelativeTime(approval.resolved_at)}
            </span>
          )
        )}
      </div>

      {approval.edited_payload && (
        <details className="text-sm">
          <summary className="cursor-pointer py-2 text-xs text-muted-foreground">
            Show original and approved payload
          </summary>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            <PayloadPreview
              label="Proposed by the agent"
              payload={approval.original_payload}
            />
            <PayloadPreview label="Approved" payload={approval.payload} />
          </div>
        </details>
      )}

      {isPending && editing && approval.payload_schema && (
        <ApprovalPayloadEditor
          schema={approval.payload_schema}
          payload={approval.payload ?? null}
          serverErrors={serverErrors}
          serverRejection={rejection}
          onEdited={(fieldName) =>
            setServerErrors((current) => {
              if (current === null || fieldName === null) return null
              if (!(fieldName in current.fields)) return current
              const { [fieldName]: _cleared, ...fields } = current.fields
              return { ...current, fields }
            })
          }
          submitting={decide.isPending}
          onApprove={approveWithEdits}
          onCancel={() => {
            setEditing(false)
            setServerErrors(null)
          }}
        />
      )}

      {isPending && !editing && (
        <div className="flex flex-wrap items-center gap-2">
          <LoadingButton
            size="sm"
            loading={
              decide.isPending && decide.variables?.decision === "approved"
            }
            disabled={decide.isPending}
            onClick={() => decide.mutate({ decision: "approved" })}
          >
            Approve
          </LoadingButton>
          <LoadingButton
            size="sm"
            variant="outline"
            loading={
              decide.isPending && decide.variables?.decision === "rejected"
            }
            disabled={decide.isPending}
            onClick={() => decide.mutate({ decision: "rejected" })}
          >
            Reject
          </LoadingButton>
          {approval.payload_schema && (
            <Button
              ref={editButtonRef}
              size="sm"
              variant="ghost"
              disabled={decide.isPending}
              onClick={() => setEditing(true)}
            >
              Edit
            </Button>
          )}
        </div>
      )}
    </li>
  )
}

function ApprovalsList({
  approvals,
  highlightedId,
  remainingFor,
  emptyText,
}: {
  approvals: ApprovalPublic[]
  highlightedId: string | undefined
  remainingFor: (approval: ApprovalPublic) => number | null
  emptyText: string
}) {
  if (approvals.length === 0) {
    return <p className="py-4 text-sm text-muted-foreground">{emptyText}</p>
  }
  return (
    <ul className="flex flex-col gap-2">
      {approvals.map((approval) => (
        <ApprovalRow
          key={approval.id}
          approval={approval}
          highlighted={approval.id === highlightedId}
          remaining={remainingFor(approval)}
        />
      ))}
    </ul>
  )
}

function ApprovalsInboxContent() {
  const { agent: agentId, approval: highlightedId } = Route.useSearch()
  const queryClient = useQueryClient()
  const { data, dataUpdatedAt } = useSuspenseQuery({
    ...approvalsQueryOptions(agentId),
    // Pending rows age; resolved ones don't. Poll only while it matters.
    refetchInterval: (query) =>
      query.state.data?.data.some((a) => a.status === "pending")
        ? PENDING_REFETCH_MS
        : false,
  })

  const pending = data.data.filter((a) => a.status === "pending")
  const history = data.data.filter((a) => a.status !== "pending")

  // One shared ticker for every countdown on the page, ticking per second
  // only once something is under an hour away (the format drops seconds
  // above that).
  const minRemaining = Math.min(
    ...pending.map(
      (a) =>
        secondsLeft(a, dataUpdatedAt, new Date()) ?? Number.POSITIVE_INFINITY,
    ),
  )
  const now = useNow(minRemaining < 3600 ? 1000 : 30_000, pending.length > 0)
  const remainingFor = (approval: ApprovalPublic) =>
    secondsLeft(approval, dataUpdatedAt, now)

  // At zero, ask the server: its expiry sweep (on read) is what actually
  // moves the row to History. Delayed and capped, so a server that still
  // answers "pending" can't turn this into a request loop.
  const anyAtZero = pending.some((a) => remainingFor(a) === 0)
  const zeroRefetches = useRef(0)
  // biome-ignore lint/correctness/useExhaustiveDependencies: dataUpdatedAt re-arms the next try after each answer
  useEffect(() => {
    if (!anyAtZero) {
      zeroRefetches.current = 0
      return
    }
    if (zeroRefetches.current >= MAX_ZERO_REFETCHES) return
    const id = window.setTimeout(() => {
      zeroRefetches.current += 1
      queryClient.invalidateQueries({ queryKey: APPROVALS_QUERY_KEY })
    }, ZERO_REFETCH_DELAY_MS)
    return () => window.clearTimeout(id)
  }, [anyAtZero, dataUpdatedAt, queryClient])

  const highlightedInHistory = history.some((a) => a.id === highlightedId)
  const highlightedPresent = data.data.some((a) => a.id === highlightedId)
  const linkedTab: Tab = highlightedInHistory ? "history" : "pending"

  // Controlled, following the linked approval: a new link (e.g. from the
  // bell while already here) and the linked row moving tabs (resolved,
  // here or elsewhere) both open the tab it now lives in. Adjusted during
  // render, not in an effect, so there's no frame on the wrong tab.
  const [tab, setTab] = useState<Tab>(linkedTab)
  const [followed, setFollowed] = useState({ id: highlightedId, linkedTab })
  if (
    highlightedId &&
    (followed.id !== highlightedId || followed.linkedTab !== linkedTab)
  ) {
    setFollowed({ id: highlightedId, linkedTab })
    setTab(linkedTab)
  }

  // Scroll to the linked row once per link and tab — also once it shows
  // up in a later poll — not every time it re-renders.
  const scrolledTo = useRef<string | null>(null)
  useEffect(() => {
    if (!highlightedId || !highlightedPresent) return
    const key = `${highlightedId}:${linkedTab}`
    if (scrolledTo.current === key) return
    const row = document.getElementById(rowElementId(highlightedId))
    if (row) {
      row.scrollIntoView({ block: "center" })
      scrolledTo.current = key
    }
  }, [highlightedId, highlightedPresent, linkedTab])

  const highlightedMissing = highlightedId !== undefined && !highlightedPresent
  const agentName = data.data[0]?.agent_name ?? "this agent"

  return (
    <div className="flex flex-col gap-3">
      {agentId && (
        <div className="flex items-center gap-2 text-sm">
          <Badge variant="secondary" className="gap-1">
            Agent: {agentName}
            <Link
              to="/agents/approvals"
              aria-label="Clear agent filter"
              className="-my-3 -mr-3 inline-flex size-11 items-center justify-center rounded-sm hover:text-foreground"
            >
              <X className="size-3" />
            </Link>
          </Badge>
        </div>
      )}
      {highlightedMissing && (
        <p role="status" className="text-sm text-muted-foreground">
          The approval from that notification isn't available any more.
        </p>
      )}
      <Tabs value={tab} onValueChange={(value) => setTab(value as Tab)}>
        <TabsList>
          <TabsTrigger value="pending">Pending ({pending.length})</TabsTrigger>
          <TabsTrigger value="history">History ({history.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="pending">
          <ApprovalsList
            approvals={pending}
            highlightedId={highlightedId}
            remainingFor={remainingFor}
            emptyText="Nothing is waiting on your decision."
          />
        </TabsContent>
        <TabsContent value="history">
          <ApprovalsList
            approvals={history}
            highlightedId={highlightedId}
            remainingFor={remainingFor}
            emptyText="No decisions yet."
          />
        </TabsContent>
      </Tabs>
    </div>
  )
}

function ApprovalsInboxFallback() {
  return (
    <div className="flex flex-col gap-2">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  )
}

function ApprovalsInbox() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1
            id={HEADING_ID}
            tabIndex={-1}
            className="text-2xl font-bold tracking-tight outline-none"
          >
            Approvals
          </h1>
          <p className="text-muted-foreground">
            Level-3 actions waiting on your decision
          </p>
        </div>
        <Link
          to="/agents"
          className="text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          Back to agents
        </Link>
      </div>
      <QueryErrorCard>
        <Suspense fallback={<ApprovalsInboxFallback />}>
          <ApprovalsInboxContent />
        </Suspense>
      </QueryErrorCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/agents/approvals")({
  component: ApprovalsInbox,
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      {
        title: "Approvals - Nexo",
      },
    ],
  }),
})
