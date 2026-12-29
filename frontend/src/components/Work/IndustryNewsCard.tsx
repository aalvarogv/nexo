import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"

/**
 * Placeholder for the industry-news magazine layout (featured story + ranked
 * list, topic filters, RSS + GDELT sources) — scoped but not built this
 * round, see GitHub issue #63. Separate from `CompanyNewsCard`, which is
 * per-application news, not this general feed.
 */
export function IndustryNewsCard() {
  return (
    <SurfaceCard className="lg:flex-1">
      <SurfaceCardHeader title="News" />
      <p className="text-sm text-muted-foreground">
        Coming soon: industry news from your RSS feeds and GDELT.
      </p>
    </SurfaceCard>
  )
}
