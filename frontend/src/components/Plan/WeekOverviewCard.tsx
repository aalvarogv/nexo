import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import type { WeekHeroStats } from "@/lib/planGroups"

/** ADR 0021 "one near-black card per section" — Plan's is this week's
 * at-a-glance numbers, next to the gradient week hero and the light
 * completed-tasks tint card. */
export function WeekOverviewCard({ stats }: { stats: WeekHeroStats }) {
  const remaining = stats.total - stats.done

  return (
    <DarkSectionCard section="plan">
      <DarkSectionCardHeader title="This week at a glance" />
      <div className="grid grid-cols-3 gap-3">
        <div>
          <p className="text-2xl font-bold">{remaining}</p>
          <p className="text-xs text-white/70">Left this week</p>
        </div>
        <div>
          <p className="text-2xl font-bold">{stats.done}</p>
          <p className="text-xs text-white/70">Done this week</p>
        </div>
        <div>
          <p className="text-2xl font-bold">{stats.overdue}</p>
          <p className="text-xs text-white/70">Overdue</p>
        </div>
      </div>
    </DarkSectionCard>
  )
}
