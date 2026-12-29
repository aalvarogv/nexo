import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { AgentsService, type JobOfferPublic } from "@/client"
import { safeHref } from "@/components/Applications/applicationStatus"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

function offersQueryOptions() {
  return {
    queryKey: ["agents", "florentino", "offers", "new"],
    queryFn: async () =>
      (await AgentsService.readOffers({ query: { status: "new", limit: 10 } }))
        .data,
  }
}

export function NewOffersList({ skip }: { skip: string | undefined }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data, isPending, isError, refetch } = useQuery(offersQueryOptions())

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

  const offers = (data?.data ?? []).filter((offer) => offer.id !== skip)

  return (
    <SurfaceCard className="desk:max-h-[200px] desk:overflow-hidden lg:w-[340px] lg:flex-none">
      <SurfaceCardHeader title="New offers" />
      {isPending ? (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 3 }, (_, i) => (
            <div
              key={i}
              className="h-16 animate-pulse rounded-2xl bg-rd-divider"
            />
          ))}
        </div>
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm text-rd-muted">
          <span>Couldn't load new offers.</span>
          <button
            type="button"
            onClick={() => refetch()}
            className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      ) : offers.length === 0 ? (
        <p className="text-sm text-rd-muted">Nothing new right now.</p>
      ) : (
        <ul className="rd-scroll-thin flex flex-col gap-2.5 desk:min-h-0 desk:flex-1 desk:overflow-y-auto">
          {offers.map((offer) => (
            <OfferRow
              key={offer.id}
              offer={offer}
              onTrack={() => track.mutate(offer.id)}
              tracking={track.isPending && track.variables === offer.id}
            />
          ))}
        </ul>
      )}
    </SurfaceCard>
  )
}

function OfferRow({
  offer,
  onTrack,
  tracking,
}: {
  offer: JobOfferPublic
  onTrack: () => void
  tracking: boolean
}) {
  return (
    <li className="flex items-center gap-2.5 border-t border-rd-divider pt-2.5 first:border-t-0 first:pt-0">
      <div className="min-w-0 flex-1">
        <div className="truncate text-[13px] font-semibold text-rd-ink">
          {offer.title}
        </div>
        <div className="truncate text-xs text-rd-muted">
          {offer.company} · {offer.fit_score} fit
        </div>
      </div>
      <button
        type="button"
        disabled={tracking}
        onClick={onTrack}
        className="min-h-9 shrink-0 rounded-full bg-rd-work-tint px-3 text-xs font-semibold text-rd-work-strong disabled:opacity-50"
      >
        Save
      </button>
      {safeHref(offer.url) && (
        <a
          href={safeHref(offer.url)}
          target="_blank"
          rel="noreferrer"
          className="min-h-9 shrink-0 rounded-full bg-rd-divider px-3 text-xs font-semibold leading-9 text-rd-ink"
        >
          Open
        </a>
      )}
    </li>
  )
}
