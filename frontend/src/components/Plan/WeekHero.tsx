import { HeroCard } from "@/components/ui/hero-card"
import { formatWeekdayShort } from "@/lib/format"
import { type WeekHeroStats, weekDates } from "@/lib/planGroups"
import { cn } from "@/lib/utils"

function WeekStrip({
  todayIso,
  dueCountByDate,
}: {
  todayIso: string
  dueCountByDate: Record<string, number>
}) {
  const dates = weekDates(todayIso)

  return (
    <div className="grid grid-cols-7 gap-2">
      {dates.map((date) => {
        const isToday = date === todayIso
        const count = dueCountByDate[date] ?? 0
        const day = Number(date.slice(8, 10))
        return (
          <div
            key={date}
            className={cn(
              "flex flex-col items-center gap-0.5 rounded-2xl py-2.5",
              isToday
                ? "bg-white text-rd-plan-strong"
                : "bg-white/14 text-white",
            )}
          >
            <span className="text-xs font-medium">
              {formatWeekdayShort(`${date}T00:00:00`)}
            </span>
            <span className="text-lg font-bold">{day}</span>
            <span className="text-[11px]" aria-hidden={count === 0}>
              {count > 0 ? `${count} due` : "\u00A0"}
            </span>
          </div>
        )
      })}
    </div>
  )
}

export function WeekHero({
  stats,
  todayIso,
}: {
  stats: WeekHeroStats
  todayIso: string
}) {
  return (
    <HeroCard
      section="plan"
      kicker="This week"
      meta={stats.overdue > 0 ? `${stats.overdue} overdue` : undefined}
    >
      {stats.total === 0 ? (
        <p className="text-base text-white/90">No tasks due this week.</p>
      ) : (
        <div className="flex items-baseline gap-2.5">
          <span className="text-6xl font-bold tracking-tight">
            {stats.done} / {stats.total}
          </span>
          <span className="text-base text-white/85">tasks done</span>
        </div>
      )}
      <WeekStrip todayIso={todayIso} dueCountByDate={stats.dueCountByDate} />
    </HeroCard>
  )
}
