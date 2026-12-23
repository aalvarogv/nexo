import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"

import {
  AgentsService,
  type JobOfferPublic,
  type RequirementsProfile,
} from "@/client"
import {
  safeHref,
  scoreBand,
} from "@/components/Applications/applicationStatus"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { formatRelativeTime } from "@/lib/relativeTime"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

const OFFER_FILTERS = ["new", "shortlisted", "discarded", "tracked"] as const
type OfferFilter = (typeof OFFER_FILTERS)[number]
const CV_MAX_CHARS = 20_000
const CV_PDF_MAX_BYTES = 5 * 1024 * 1024

export function toList(value: string): string[] {
  return [
    ...new Set(
      value
        .split(",")
        .map((v) => v.trim())
        .filter(Boolean),
    ),
  ]
}

export function clampScore(value: string): number {
  const n = Number.parseInt(value, 10)
  return Number.isNaN(n) ? 50 : Math.min(100, Math.max(0, n))
}

export function explanationOf(offer: Pick<JobOfferPublic, "fit_explanation">) {
  const raw = offer.fit_explanation as Record<string, unknown>
  const strings = (key: string) =>
    Array.isArray(raw?.[key])
      ? (raw[key] as unknown[]).filter(
          (x): x is string => typeof x === "string",
        )
      : []
  return {
    matched: strings("matched"),
    missing: strings("missing"),
    reasons: strings("reasons"),
  }
}

function LoadError({ what, onRetry }: { what: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-start gap-2">
      <p className="text-sm text-destructive">Couldn't load {what}.</p>
      <Button variant="outline" className="min-h-11" onClick={onRetry}>
        Retry
      </Button>
    </div>
  )
}

function ProfileForm() {
  const query = useQuery({
    queryKey: ["florentino", "profile"],
    queryFn: async () => (await AgentsService.readProfile()).data,
  })
  if (query.isPending) return <Skeleton className="h-48 w-full" />
  if (query.isError)
    return (
      <LoadError what="your requirements" onRetry={() => query.refetch()} />
    )
  // Keyed by the saved values: a background refetch with the same values
  // never resets what the owner is typing; a save remounts with the result.
  return <ProfileFields key={JSON.stringify(query.data)} profile={query.data} />
}

function ProfileFields({ profile }: { profile: RequirementsProfile }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [fields, setFields] = useState({
    roles: profile.roles?.join(", ") ?? "",
    locations: profile.locations?.join(", ") ?? "",
    keywords: profile.keywords?.join(", ") ?? "",
    excluded: profile.excluded_companies?.join(", ") ?? "",
    seniority: (profile.seniority ?? "junior") as string,
    remote: profile.remote_ok ?? true,
    minScore: String(profile.min_score ?? 50),
  })
  const save = useMutation({
    mutationFn: (body: RequirementsProfile) =>
      AgentsService.updateProfile({ body }),
    onSuccess: () => showSuccessToast("Profile saved"),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["florentino", "profile"] }),
  })

  const text = (
    key: "roles" | "locations" | "keywords" | "excluded",
    label: string,
  ) => (
    <div className="flex flex-col gap-1 text-sm">
      <label htmlFor={`profile-${key}`} className="font-medium">
        {label}
      </label>
      <Input
        id={`profile-${key}`}
        value={fields[key]}
        onChange={(event) =>
          setFields({ ...fields, [key]: event.target.value })
        }
        placeholder="Comma-separated"
      />
    </div>
  )

  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate({
          roles: toList(fields.roles),
          locations: toList(fields.locations),
          keywords: toList(fields.keywords),
          excluded_companies: toList(fields.excluded),
          seniority: fields.seniority as RequirementsProfile["seniority"],
          remote_ok: fields.remote,
          min_score: clampScore(fields.minScore),
        })
      }}
    >
      {text("roles", "Roles")}
      {text("locations", "Locations")}
      {text("keywords", "Keywords")}
      {text("excluded", "Excluded companies")}
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Seniority</span>
        <select
          value={fields.seniority}
          onChange={(event) =>
            setFields({ ...fields, seniority: event.target.value })
          }
          className="min-h-11 rounded-md border bg-background px-3"
        >
          {["intern", "junior", "mid", "senior"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <div className="flex flex-col gap-1 text-sm">
        <label htmlFor="profile-min-score" className="font-medium">
          Minimum score to notify (0–100)
        </label>
        <Input
          id="profile-min-score"
          inputMode="numeric"
          value={fields.minScore}
          onChange={(event) =>
            setFields({ ...fields, minScore: event.target.value })
          }
          onBlur={() =>
            setFields({
              ...fields,
              minScore: String(clampScore(fields.minScore)),
            })
          }
        />
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={fields.remote}
          onChange={(event) =>
            setFields({ ...fields, remote: event.target.checked })
          }
          className="size-5"
        />
        Remote offers are fine anywhere
      </label>
      <Button
        type="submit"
        className="min-h-11 self-end sm:col-span-2 sm:justify-self-start"
        disabled={save.isPending}
      >
        Save profile
      </Button>
    </form>
  )
}

function CvSection() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [text, setText] = useState("")
  const [filename, setFilename] = useState("cv.txt")
  // Bumped after an upload to clear the file input (same file can be re-picked).
  const [fileInputKey, setFileInputKey] = useState(0)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const query = useQuery({
    queryKey: ["florentino", "cv"],
    queryFn: async () => (await AgentsService.readCv()).data,
  })
  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["florentino", "cv"] })
  const upload = useMutation({
    mutationFn: () =>
      AgentsService.uploadCv({ body: { filename, content: text } }),
    onSuccess: () => {
      showSuccessToast("CV saved")
      setText("")
      setFilename("cv.txt")
      setFileInputKey((k) => k + 1)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const remove = useMutation({
    mutationFn: () => AgentsService.deleteCv(),
    onSuccess: () => {
      showSuccessToast("CV deleted")
      setConfirmDelete(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const uploadPdf = useMutation({
    mutationFn: (file: File) => AgentsService.uploadCvPdf({ body: { file } }),
    onSuccess: () => {
      showSuccessToast("CV saved")
      setFileInputKey((k) => k + 1)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  if (query.isError)
    return <LoadError what="your CV's status" onRetry={() => query.refetch()} />
  const data = query.data

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted-foreground">
        Plain text only. It's stored in Nexo's database, used only to score
        offers on this server, and never shown again or sent to any model.
      </p>
      {query.isPending ? (
        <Skeleton className="h-6 w-48" />
      ) : data ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span data-testid="cv-status">
            {data.filename} · {data.characters} characters · uploaded{" "}
            {formatRelativeTime(data.uploaded_at)}
          </span>
          {confirmDelete ? (
            <>
              <Button
                variant="destructive"
                className="min-h-11"
                onClick={() => remove.mutate()}
                disabled={remove.isPending}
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
              Delete CV
            </Button>
          )}
        </div>
      ) : (
        <p className="text-sm" data-testid="cv-status">
          No CV uploaded.
        </p>
      )}
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Load a .txt or .md file</span>
        <input
          key={fileInputKey}
          type="file"
          accept=".txt,.md,text/plain,text/markdown"
          className="min-h-11 text-sm"
          onChange={async (event) => {
            const file = event.target.files?.[0]
            if (!file) return
            setFilename(file.name.slice(0, 255))
            setText((await file.text()).slice(0, CV_MAX_CHARS))
          }}
        />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Or upload a PDF</span>
        <input
          key={`pdf-${fileInputKey}`}
          type="file"
          accept=".pdf,application/pdf"
          className="min-h-11 text-sm"
          disabled={uploadPdf.isPending}
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (!file) return
            if (file.size > CV_PDF_MAX_BYTES) {
              showErrorToast(
                `PDF too large (max ${CV_PDF_MAX_BYTES / 1024 / 1024} MB)`,
              )
              setFileInputKey((k) => k + 1)
              return
            }
            uploadPdf.mutate(file)
          }}
        />
        <span className="text-xs text-muted-foreground">
          Text is extracted locally and never sent anywhere to parse it.
        </span>
      </label>
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Or paste it</span>
        <textarea
          value={text}
          maxLength={CV_MAX_CHARS}
          rows={4}
          onChange={(event) => setText(event.target.value)}
          className="rounded-md border bg-background p-3"
        />
      </label>
      {data && (
        <p className="text-xs text-muted-foreground">
          Saving replaces the CV you uploaded before.
        </p>
      )}
      <Button
        className="min-h-11 self-start"
        disabled={!text.trim() || upload.isPending || query.isPending}
        onClick={() => upload.mutate()}
      >
        {data ? "Replace CV" : "Save CV"}
      </Button>
    </div>
  )
}

function OfferRow({ offer }: { offer: JobOfferPublic }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const explanation = explanationOf(offer)
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["florentino", "offers"] })
    queryClient.invalidateQueries({ queryKey: ["applications"] })
  }
  const setStatus = useMutation({
    mutationFn: (status: "shortlisted" | "discarded" | "new") =>
      AgentsService.updateOffer({
        path: { offer_id: offer.id },
        body: { status },
      }),
    onSuccess: (_data, status) => showSuccessToast(`Offer ${status}`),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const track = useMutation({
    mutationFn: () =>
      AgentsService.trackOffer({ path: { offer_id: offer.id } }),
    onSuccess: () =>
      showSuccessToast("Application created, with its preparation pack"),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })
  const link = safeHref(offer.url)
  const busy = setStatus.isPending || track.isPending

  return (
    <li
      className="flex flex-col gap-2 rounded-lg border p-3"
      data-testid="offer-row"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium [overflow-wrap:anywhere]">
          {offer.title}
        </span>
        <Badge variant="outline">
          {offer.fit_score} · {scoreBand(offer.fit_score)} fit
        </Badge>
        <Badge variant="secondary">{offer.status}</Badge>
      </div>
      <p className="text-sm text-muted-foreground [overflow-wrap:anywhere]">
        {offer.company}
        {offer.location ? ` · ${offer.location}` : ""}
        {offer.remote ? " · remote" : ""} · {offer.source}
      </p>
      {explanation.matched.length > 0 && (
        <p className="text-xs">Matches: {explanation.matched.join(", ")}</p>
      )}
      {explanation.missing.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Missing: {explanation.missing.join(", ")}
        </p>
      )}
      {explanation.reasons.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {explanation.reasons.join(" · ")}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {offer.status !== "tracked" && (
          <>
            <Button
              size="sm"
              className="min-h-11"
              disabled={busy}
              onClick={() => track.mutate()}
            >
              Track application
            </Button>
            {offer.status !== "shortlisted" && (
              <Button
                size="sm"
                variant="outline"
                className="min-h-11"
                disabled={busy}
                onClick={() => setStatus.mutate("shortlisted")}
              >
                Shortlist
              </Button>
            )}
            {offer.status !== "discarded" && (
              <Button
                size="sm"
                variant="outline"
                className="min-h-11"
                disabled={busy}
                onClick={() => setStatus.mutate("discarded")}
              >
                Discard
              </Button>
            )}
          </>
        )}
        {offer.status === "tracked" && (
          <Link
            to="/applications"
            className="inline-flex min-h-11 items-center text-sm underline"
          >
            In your applications
          </Link>
        )}
        {link && (
          <a
            href={link}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center text-sm underline"
          >
            View offer<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>
    </li>
  )
}

function OfferList() {
  const [filter, setFilter] = useState<OfferFilter | null>("new")
  const query = useQuery({
    queryKey: ["florentino", "offers", filter],
    queryFn: async () =>
      (
        await AgentsService.readOffers({
          query: { status: filter ?? undefined, limit: 50 },
        })
      ).data,
    placeholderData: keepPreviousData,
  })
  return (
    <div className="flex flex-col gap-3">
      <fieldset className="flex flex-wrap gap-2">
        <legend className="sr-only">Filter offers</legend>
        {[...OFFER_FILTERS, null].map((value) => (
          <Button
            key={value ?? "all"}
            type="button"
            size="sm"
            variant={filter === value ? "default" : "outline"}
            aria-pressed={filter === value}
            className="min-h-11"
            onClick={() => setFilter(value)}
          >
            {value ?? "All"}
          </Button>
        ))}
      </fieldset>
      {query.isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm text-destructive">Couldn't load offers.</p>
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
          No offers here. Florentino stores offers on live runs; in dry-run it
          only shows what it would store.
        </p>
      ) : (
        <ul
          className={cn(
            "flex flex-col gap-2",
            query.isPlaceholderData && "opacity-60",
          )}
        >
          {query.data.data.map((offer) => (
            <OfferRow key={offer.id} offer={offer} />
          ))}
        </ul>
      )}
    </div>
  )
}

export function FlorentinoPanel() {
  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="offers-heading" className="flex flex-col gap-3">
        <h2 id="offers-heading" className="text-lg font-semibold">
          Offers
        </h2>
        <OfferList />
      </section>
      <section
        aria-labelledby="profile-heading"
        className="flex flex-col gap-3"
      >
        <h2 id="profile-heading" className="text-lg font-semibold">
          Your requirements
        </h2>
        <ProfileForm />
      </section>
      <section aria-labelledby="cv-heading" className="flex flex-col gap-3">
        <h2 id="cv-heading" className="text-lg font-semibold">
          CV
        </h2>
        <CvSection />
      </section>
    </div>
  )
}
