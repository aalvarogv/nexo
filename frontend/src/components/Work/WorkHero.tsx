import { useMutation, useQueryClient } from "@tanstack/react-query"

import type { JobOfferPublic } from "@/client"
import { AgentsService } from "@/client"
import { HeroCard } from "@/components/ui/hero-card"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { formatRelativeTime } from "@/lib/format"
import { handleError } from "@/utils"
import { safeHref } from "../Applications/applicationStatus"

interface WorkHeroProps {
  offer: JobOfferPublic | undefined
  isPending: boolean
  isError: boolean
  onRetry: () => void
}

// The hero is capped at 200px tall (HeroCard, the one-screen rule) and
// doesn't clip overflow, so an offer with many matched/missing skills must
// still fit: shown chips are capped, with the rest folded into a count.
const MAX_FIT_CHIPS = 6

function fitChips(offer: JobOfferPublic): { text: string; matched: boolean }[] {
  const matched = Array.isArray(offer.fit_explanation.matched)
    ? (offer.fit_explanation.matched as unknown[]).filter(
        (t): t is string => typeof t === "string",
      )
    : []
  const missing = Array.isArray(offer.fit_explanation.missing)
    ? (offer.fit_explanation.missing as unknown[]).filter(
        (t): t is string => typeof t === "string",
      )
    : []
  const all = [
    ...matched.map((t) => ({ text: `${t} · match`, matched: true })),
    ...missing.map((t) => ({ text: `${t} · missing`, matched: false })),
  ]
  const shown = all.slice(0, MAX_FIT_CHIPS)
  const hidden = all.length - shown.length
  return hidden > 0
    ? [...shown, { text: `+${hidden} more`, matched: false }]
    : shown
}

export function WorkHero({
  offer,
  isPending,
  isError,
  onRetry,
}: WorkHeroProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const track = useMutation({
    mutationFn: (offerId: string) =>
      AgentsService.trackOffer({ path: { offer_id: offerId } }),
    onSuccess: () => {
      showSuccessToast("Added to your applications")
      queryClient.invalidateQueries({ queryKey: ["applications"] })
      queryClient.invalidateQueries({
        queryKey: ["agents", "florentino", "offers"],
      })
    },
    onError: handleError.bind(showErrorToast),
  })

  if (isPending) {
    return (
      <HeroCard section="work" kicker="Best match">
        <div className="mt-auto h-10 w-40 animate-pulse rounded-lg bg-white/20" />
      </HeroCard>
    )
  }

  if (isError) {
    return (
      <HeroCard section="work" kicker="Best match">
        <div className="mt-auto flex items-center gap-3 text-sm text-white/85">
          <span>Couldn't load today's best match.</span>
          <button
            type="button"
            onClick={onRetry}
            className="min-h-11 font-semibold text-white underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      </HeroCard>
    )
  }

  if (!offer) {
    return (
      <HeroCard section="work" kicker="Best match">
        <p className="mt-auto text-sm text-white/85">
          No new offers yet. Florentino collects them on its own schedule —
          check back later, or run it now from its agent page.
        </p>
      </HeroCard>
    )
  }

  return (
    <HeroCard section="work" kicker="Best match today">
      <div className="flex flex-wrap items-center gap-4">
        <span className="text-7xl font-bold tracking-tight">
          {offer.fit_score}
        </span>
        <div>
          <div className="text-xl font-bold">{offer.title}</div>
          <div className="mt-1 text-sm text-white/85">
            {offer.company}
            {offer.location && ` · ${offer.location}`}
            {offer.remote && " · Remote"}
            {offer.posted_at &&
              ` · posted ${formatRelativeTime(offer.posted_at)}`}
          </div>
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {fitChips(offer).map((chip) => (
          <span
            key={chip.text}
            className={
              chip.matched
                ? "rounded-full bg-white/20 px-3 py-1.5 text-[13px] font-semibold"
                : "rounded-full bg-black/18 px-3 py-1.5 text-[13px] font-semibold"
            }
          >
            {chip.text}
          </span>
        ))}
      </div>
      <div className="mt-auto flex flex-wrap gap-2.5">
        <LoadingButton
          loading={track.isPending}
          onClick={() => track.mutate(offer.id)}
          className="h-11 rounded-full bg-white px-5 text-sm font-semibold text-rd-work-strong hover:bg-white/90"
        >
          Track this application
        </LoadingButton>
        {safeHref(offer.url) && (
          <a
            href={safeHref(offer.url)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-11 items-center rounded-full border border-white/50 px-5 text-sm font-semibold text-white"
          >
            View original
          </a>
        )}
      </div>
    </HeroCard>
  )
}
