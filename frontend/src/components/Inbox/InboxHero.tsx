import { Link } from "@tanstack/react-router"

import { HeroCard } from "@/components/ui/hero-card"
import { useBuiltAgentSlugs } from "@/hooks/useAgentBySlug"
import { AGENT_NAMES } from "@/lib/mailCategory"

interface InboxHeroProps {
  pendingDrafts: number
  totalMail: number
  routed: Record<string, number>
  patAgentId: string | undefined
  isPending: boolean
}

export function InboxHero({
  pendingDrafts,
  totalMail,
  routed,
  patAgentId,
  isPending,
}: InboxHeroProps) {
  const builtAgentSlugs = useBuiltAgentSlugs()
  // A message routed to an agent that doesn't exist yet (e.g. Casio) was
  // never delivered — it's held until that agent ships, never worded as
  // if it already reached somewhere.
  const routedParts = Object.entries(routed).map(([slug, count]) => {
    const name = AGENT_NAMES[slug] ?? slug
    return builtAgentSlugs.has(slug)
      ? `${count} to ${name}`
      : `${count} held for ${name} (not built yet)`
  })

  if (isPending) {
    return (
      <HeroCard section="inbox" kicker="Now">
        <div className="mt-auto h-10 w-40 animate-pulse rounded-lg bg-white/20" />
      </HeroCard>
    )
  }

  return (
    <HeroCard section="inbox" kicker="Now">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-baseline gap-2.5">
            <span className="text-6xl font-bold tracking-tight">
              {pendingDrafts}
            </span>
            <span className="text-base text-white/85">
              {pendingDrafts === 1
                ? "reply drafted, waiting for you"
                : "replies drafted, waiting for you"}
            </span>
          </div>
          <p className="mt-2 text-sm text-white/80">
            {totalMail} email{totalMail === 1 ? "" : "s"} stored
            {routedParts.length > 0 && ` · ${routedParts.join(" · ")}`}
          </p>
        </div>
        {pendingDrafts > 0 && (
          <Link
            to="/agents/approvals"
            search={{ agent: patAgentId }}
            className="inline-flex h-11 items-center rounded-full bg-white px-5 text-sm font-semibold text-rd-inbox-strong"
          >
            Review drafts
          </Link>
        )}
      </div>
    </HeroCard>
  )
}
