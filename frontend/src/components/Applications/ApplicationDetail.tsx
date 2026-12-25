import {
  useMutation,
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import { ExternalLink } from "lucide-react"
import { Suspense, useState } from "react"

import { AgentsService, type JobApplicationUpdate } from "@/client"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { formatShortDate, formatTime } from "@/lib/format"
import { handleError } from "@/utils"
import {
  APPLICATION_STATUSES,
  isApplicationStatus,
  safeHref,
  statusClass,
} from "./applicationStatus"

type PrepPack = {
  cover_letter?: unknown
  cover_letter_status?: unknown
  answers?: unknown
  apply_link?: unknown
  note?: unknown
}

const COVER_LETTER_STATUSES = ["pending", "ready", "fallback"] as const
type CoverLetterStatus = (typeof COVER_LETTER_STATUSES)[number]

// prep_pack is a free-form JSON column: narrow it instead of trusting it.
export function readPrepPack(raw: unknown) {
  const pack = (raw && typeof raw === "object" ? raw : {}) as PrepPack
  const answers = Array.isArray(pack.answers)
    ? pack.answers.filter(
        (a): a is { question: string; answer: string } =>
          !!a &&
          typeof a === "object" &&
          typeof (a as { question?: unknown }).question === "string" &&
          typeof (a as { answer?: unknown }).answer === "string",
      )
    : []
  const status = COVER_LETTER_STATUSES.find(
    (s) => s === pack.cover_letter_status,
  )
  return {
    coverLetter:
      typeof pack.cover_letter === "string" ? pack.cover_letter : null,
    coverLetterStatus: status as CoverLetterStatus | undefined,
    answers,
    applyLink:
      typeof pack.apply_link === "string"
        ? safeHref(pack.apply_link)
        : undefined,
    note: typeof pack.note === "string" ? pack.note : null,
  }
}

function CompanyBrief({ applicationId }: { applicationId: string }) {
  const { data } = useSuspenseQuery({
    queryKey: ["applications", applicationId, "brief"],
    queryFn: async () =>
      (
        await AgentsService.companyBrief({
          path: { application_id: applicationId },
        })
      ).data,
  })
  return (
    <section aria-labelledby="brief-heading" className="flex flex-col gap-2">
      <h2 id="brief-heading" className="text-lg font-semibold">
        Company brief
      </h2>
      <ul className="list-disc pl-5 text-sm">
        {data.facts.map((fact) => (
          <li key={fact} className="[overflow-wrap:anywhere]">
            {fact}
          </li>
        ))}
      </ul>
      <h3 className="text-sm font-medium text-muted-foreground">Recent news</h3>
      {data.news_source === "gdelt" && data.news.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Found via{" "}
          <a
            href="https://www.gdeltproject.org"
            target="_blank"
            rel="noopener noreferrer"
            className="underline"
          >
            the GDELT Project
          </a>
          .
        </p>
      )}
      {data.news.length === 0 ? (
        <p className="text-sm text-muted-foreground">{data.news_note}</p>
      ) : (
        <ul className="flex flex-col gap-2" data-testid="news-list">
          {data.news.map((item) => (
            <li key={item.id} className="rounded-lg border p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline">{item.category}</Badge>
                <span className="text-muted-foreground">
                  {formatShortDate(item.published_at)}
                </span>
              </div>
              <p className="mt-1">{item.point}</p>
              {safeHref(item.url) && (
                <a
                  href={safeHref(item.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-1 inline-flex min-h-11 items-center gap-1 text-xs underline [overflow-wrap:anywhere]"
                >
                  {item.headline} — {item.source_domain}
                  <ExternalLink className="size-3" aria-hidden />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function PrepPackSection({
  raw,
  onRefresh,
  refreshing,
}: {
  raw: unknown
  onRefresh: () => void
  refreshing: boolean
}) {
  const pack = readPrepPack(raw)
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isPending = pack.coverLetterStatus === "pending"
  // Only polled while a draft is actually pending: a cover letter stuck
  // "Drafting…" forever looks like nothing is happening, so this is what
  // tells the owner whether to go start the local worker.
  const { data: workerStatus } = useQuery({
    queryKey: ["agents", "llm-jobs", "status"],
    queryFn: async () =>
      (await AgentsService.readLocalWorkerStatus()).data ?? null,
    enabled: isPending,
    refetchInterval: isPending ? 2 * 60 * 1000 : false,
  })
  return (
    <section aria-labelledby="prep-heading" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="prep-heading" className="text-lg font-semibold">
          Preparation pack
        </h2>
        <Button
          variant="outline"
          className="min-h-11"
          onClick={onRefresh}
          disabled={refreshing}
        >
          Refresh pack
        </Button>
      </div>
      {pack.note && (
        <p className="text-xs text-muted-foreground">{pack.note}</p>
      )}
      {pack.coverLetter ? (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium text-muted-foreground">
              Cover letter
            </h3>
            {pack.coverLetterStatus === "pending" &&
              (workerStatus?.offline && workerStatus.pending_since ? (
                <Badge variant="outline">
                  Waiting for your local worker since{" "}
                  {formatTime(workerStatus.pending_since)}
                </Badge>
              ) : (
                <Badge variant="outline">Drafting a grounded version…</Badge>
              ))}
            {pack.coverLetterStatus === "ready" && (
              <Badge variant="outline">Grounded in your CV</Badge>
            )}
          </div>
          <p className="whitespace-pre-wrap rounded-lg bg-muted p-3 text-sm [overflow-wrap:anywhere]">
            {pack.coverLetter}
          </p>
          <Button
            variant="outline"
            className="min-h-11 self-start"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(pack.coverLetter ?? "")
                showSuccessToast("Cover letter copied")
              } catch {
                showErrorToast("Couldn't copy: select the text instead")
              }
            }}
          >
            Copy cover letter
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          No pack yet: refresh it.
        </p>
      )}
      {pack.answers.length > 0 && (
        <dl className="flex flex-col gap-2 text-sm">
          {pack.answers.map((a, index) => (
            <div key={`${index}-${a.question}`}>
              <dt className="font-medium">{a.question}</dt>
              <dd className="text-muted-foreground [overflow-wrap:anywhere]">
                {a.answer}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {pack.applyLink && (
        <a
          href={pack.applyLink}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center gap-1 self-start text-sm underline"
        >
          Apply on the company's site
          <ExternalLink className="size-3" aria-hidden />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      )}
    </section>
  )
}

function StatusForm({
  status: savedStatus,
  notes: savedNotes,
  saving,
  onSave,
}: {
  status: string
  notes: string
  saving: boolean
  onSave: (body: JobApplicationUpdate) => void
}) {
  const [status, setStatus] = useState(savedStatus)
  const [notes, setNotes] = useState(savedNotes)
  const dirty = status !== savedStatus || notes !== savedNotes
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault()
        const body: JobApplicationUpdate = {}
        if (status !== savedStatus && isApplicationStatus(status))
          body.status = status
        if (notes !== savedNotes) body.notes = notes.trim() || null
        onSave(body)
      }}
    >
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Status</span>
        <select
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="min-h-11 max-w-xs rounded-md border bg-background px-3"
        >
          {!isApplicationStatus(savedStatus) && (
            <option value={savedStatus}>{savedStatus}</option>
          )}
          {APPLICATION_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Notes</span>
        <textarea
          value={notes}
          maxLength={2000}
          rows={3}
          onChange={(event) => setNotes(event.target.value)}
          className="rounded-md border bg-background p-3"
        />
      </label>
      <Button
        type="submit"
        className="min-h-11 self-start"
        disabled={saving || !dirty}
      >
        Save changes
      </Button>
    </form>
  )
}

export function ApplicationDetail({
  applicationId,
}: {
  applicationId: string
}) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: application } = useSuspenseQuery({
    queryKey: ["applications", applicationId],
    queryFn: async () =>
      (
        await AgentsService.readApplication({
          path: { application_id: applicationId },
        })
      ).data,
  })
  const [confirmDelete, setConfirmDelete] = useState(false)

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["applications"] })
  const update = useMutation({
    mutationFn: (body: JobApplicationUpdate) =>
      AgentsService.updateApplication({
        path: { application_id: applicationId },
        body,
      }),
    onSuccess: () => showSuccessToast("Application updated"),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const refresh = useMutation({
    mutationFn: () =>
      AgentsService.refreshPrepPack({
        path: { application_id: applicationId },
      }),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const remove = useMutation({
    mutationFn: () =>
      AgentsService.deleteApplication({
        path: { application_id: applicationId },
      }),
    onSuccess: () => {
      // Drop this application's own queries first, so nothing refetches
      // (and 404s) on the way out.
      queryClient.removeQueries({ queryKey: ["applications", applicationId] })
      showSuccessToast("Application deleted")
      navigate({ to: "/work" })
      invalidate()
    },
    onError: handleError.bind(showErrorToast),
  })
  const link = safeHref(application.link)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <Link
          to="/work"
          className="inline-flex min-h-11 items-center text-sm underline"
        >
          ← All applications
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold tracking-tight [overflow-wrap:anywhere]">
            {application.role}
          </h1>
          <Badge variant="outline" className={statusClass(application.status)}>
            {application.status}
          </Badge>
        </div>
        <p className="text-muted-foreground [overflow-wrap:anywhere]">
          {application.company}
        </p>
        {link && (
          <a
            href={link}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center gap-1 self-start text-sm underline"
          >
            Open the offer
            <ExternalLink className="size-3" aria-hidden />
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        )}
      </div>

      <StatusForm
        key={application.updated_at}
        status={application.status}
        notes={application.notes ?? ""}
        saving={update.isPending}
        onSave={(body) => update.mutate(body)}
      />

      {/* Its own boundary: a slow or failing brief never hides the form. */}
      <QueryErrorCard>
        <Suspense fallback={<Skeleton className="h-32 w-full" />}>
          <CompanyBrief applicationId={applicationId} />
        </Suspense>
      </QueryErrorCard>
      <PrepPackSection
        raw={application.prep_pack}
        onRefresh={() => refresh.mutate()}
        refreshing={refresh.isPending}
      />

      <div className="flex flex-wrap gap-2 border-t pt-4">
        {confirmDelete ? (
          <>
            <Button
              variant="destructive"
              className="min-h-11"
              disabled={remove.isPending}
              onClick={() => remove.mutate()}
            >
              Confirm delete
            </Button>
            <Button
              variant="outline"
              className="min-h-11"
              onClick={() => setConfirmDelete(false)}
            >
              Cancel
            </Button>
          </>
        ) : (
          <Button
            variant="outline"
            className="min-h-11"
            onClick={() => setConfirmDelete(true)}
          >
            Delete application
          </Button>
        )}
      </div>
    </div>
  )
}

export function ApplicationDetailFallback() {
  return (
    <div className="flex flex-col gap-4">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-40 w-full" />
    </div>
  )
}
