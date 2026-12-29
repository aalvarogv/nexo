import { Link } from "@tanstack/react-router"
import { ChevronLeft, ChevronRight } from "lucide-react"

import { HeroCard } from "@/components/ui/hero-card"
import { formatShortDate, formatWeekdayShort } from "@/lib/format"
import {
  shiftIsoDate,
  startOfWeek,
  type WeekHeroStats,
  weekDates,
} from "@/lib/planGroups"
import { cn } from "@/lib/utils"

/** Search for `/plan`; omit `date` entirely when it lands back on today. */
function dateSearch(date: string, todayIso: string) {
  return { date: date === todayIso ? undefined : date }
}

function WeekStrip({
  todayIso,
  selectedIso,
  dueCountByDate,
}: {
  todayIso: string
  selectedIso: string
  dueCountByDate: Record<string, number>
}) {
  const dates = weekDates(selectedIso)

  return (
    <div className="grid grid-cols-7 gap-2">
      {dates.map((date) => {
        const isSelected = date === selectedIso
        const isToday = date === todayIso
        const count = dueCountByDate[date] ?? 0
        const day = Number(date.slice(8, 10))
        return (
          <Link
            key={date}
            to="/plan"
            search={dateSearch(date, todayIso)}
            replace
            data-testid={`week-day-${date}`}
            aria-current={isSelected ? "date" : undefined}
            aria-label={`${formatWeekdayShort(`${date}T00:00:00`)} ${day}${isToday ? " (today)" : ""}${count > 0 ? `, ${count} due` : ""}`}
            className={cn(
              "flex flex-col items-center gap-0.5 rounded-2xl py-2.5",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white",
              isSelected
                ? "bg-white text-rd-plan-strong"
                : "bg-white/14 text-white",
            )}
          >
            <span className="text-xs font-medium">
              {formatWeekdayShort(`${date}T00:00:00`)}
            </span>
            <span className="relative text-lg font-bold">
              {day}
              {isToday && !isSelected && (
                <span
                  aria-hidden="true"
                  className="absolute -bottom-1 left-1/2 size-1 -translate-x-1/2 rounded-full bg-white"
                />
              )}
            </span>
            <span className="text-[11px]" aria-hidden={count === 0}>
              {count > 0 ? `${count} due` : "\u00A0"}
            </span>
          </Link>
        )
      })}
    </div>
  )
}

export function WeekHero({
  stats,
  todayIso,
  selectedIso,
}: {
  stats: WeekHeroStats
  todayIso: string
  selectedIso: string
}) {
  const isCurrentWeek = startOfWeek(selectedIso) === startOfWeek(todayIso)
  const kicker = isCurrentWeek
    ? "This week"
    : `Week of ${formatShortDate(`${startOfWeek(selectedIso)}T00:00:00`)}`

  return (
    <HeroCard
      section="plan"
      kicker={kicker}
      meta={stats.overdue > 0 ? `${stats.overdue} overdue` : undefined}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        {stats.total === 0 ? (
          <p className="text-base text-white/90">No tasks due this week.</p>
        ) : (
          <div className="flex items-baseline gap-2.5">
            <span className="text-4xl font-bold tracking-tight md:text-6xl">
              {stats.done} / {stats.total}
            </span>
            <span className="text-base text-white/85">tasks done</span>
          </div>
        )}
        <div className="flex items-center gap-1.5">
          {!isCurrentWeek && (
            <Link
              to="/plan"
              search={{ date: undefined }}
              replace
              aria-label="Jump to today"
              className="rounded-full bg-white/14 px-3 py-1.5 text-xs font-semibold text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              Today
            </Link>
          )}
          <Link
            to="/plan"
            search={dateSearch(shiftIsoDate(selectedIso, -7), todayIso)}
            replace
            aria-label="Previous week"
            className="flex size-9 items-center justify-center rounded-full bg-white/14 text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
          >
            <ChevronLeft className="size-4" />
          </Link>
          <Link
            to="/plan"
            search={dateSearch(shiftIsoDate(selectedIso, 7), todayIso)}
            replace
            aria-label="Next week"
            className="flex size-9 items-center justify-center rounded-full bg-white/14 text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
          >
            <ChevronRight className="size-4" />
          </Link>
        </div>
      </div>
      <WeekStrip
        todayIso={todayIso}
        selectedIso={selectedIso}
        dueCountByDate={stats.dueCountByDate}
      />
    </HeroCard>
  )
}
