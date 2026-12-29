import { useQuery } from "@tanstack/react-query"

import { AgentsService, type JobApplicationPublic } from "@/client"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatShortDate } from "@/lib/format"
import { cn } from "@/lib/utils"

interface CompanyNewsCardProps {
  application: JobApplicationPublic | undefined
  isPending: boolean
  isError: boolean
  onRetry: () => void
  className?: string
}

// The company this spotlights isn't necessarily the hero offer's company —
// Florentino only has a news brief for a company once you've tracked an
// application there, so this picks whichever tracked application is most
// worth a look right now (interview stage first, else the most recently
// updated one) rather than assuming it matches the hero.
export function CompanyNewsCard({
  application,
  isPending,
  isError,
  onRetry,
  className,
}: CompanyNewsCardProps) {
  const {
    data: brief,
    isError: isBriefError,
    refetch: refetchBrief,
  } = useQuery({
    queryKey: ["applications", application?.id, "brief"],
    enabled: application !== undefined,
    queryFn: async () =>
      (
        await AgentsService.companyBrief({
          path: { application_id: application!.id },
        })
      ).data,
  })

  if (isPending) {
    return (
      <SurfaceCard className={cn("lg:flex-1", className)}>
        <SurfaceCardHeader title="Company news" />
        <div className="h-20 animate-pulse rounded-2xl bg-rd-divider" />
      </SurfaceCard>
    )
  }

  if (isError) {
    return (
      <SurfaceCard className={cn("lg:flex-1", className)}>
        <SurfaceCardHeader title="Company news" />
        <div className="flex items-center gap-3 text-sm text-rd-muted">
          <span>Couldn't load your applications.</span>
          <button
            type="button"
            onClick={onRetry}
            className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      </SurfaceCard>
    )
  }

  if (!application) {
    return (
      <SurfaceCard className={cn("lg:flex-1", className)}>
        <SurfaceCardHeader title="Company news" />
        <p className="text-sm text-rd-muted">
          Track an application to see what Florentino finds about the company.
        </p>
      </SurfaceCard>
    )
  }

  return (
    <SurfaceCard className={cn("lg:flex-1 overflow-hidden", className)}>
      <SurfaceCardHeader
        title={`${application.company} in the news`}
        trailing={<span className="text-xs text-rd-muted">Last 90 days</span>}
      />
      <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto">
        {!brief && isBriefError ? (
          <div className="flex items-center gap-3 text-sm text-rd-muted">
            <span>Couldn't load company news.</span>
            <button
              type="button"
              onClick={() => refetchBrief()}
              className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
            >
              Retry
            </button>
          </div>
        ) : !brief ? (
          <div className="h-20 animate-pulse rounded-2xl bg-rd-divider" />
        ) : brief.news.length === 0 ? (
          <p className="text-sm text-rd-muted">
            {brief.news_note ?? "No news found."}
          </p>
        ) : (
          <ul className="flex flex-col gap-2.5">
            {brief.news.map((item) => (
              <li
                key={item.id}
                className="flex gap-3 border-t border-rd-divider pt-2.5 first:border-t-0 first:pt-0"
              >
                <span className="w-14 shrink-0 text-xs font-semibold text-rd-work-strong">
                  {formatShortDate(item.published_at)}
                </span>
                <span className="text-[13px] leading-[1.45] text-rd-ink-2">
                  {item.point}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {brief && (
        <p className="shrink-0 text-xs text-rd-muted">
          Source:{" "}
          {brief.news_source === "gdelt" ? "GDELT Project" : "mock data"}.
          Summaries written from the linked articles.
        </p>
      )}
    </SurfaceCard>
  )
}
