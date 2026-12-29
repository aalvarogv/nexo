import { Link } from "@tanstack/react-router"

import type { TaskPublic } from "@/client"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { formatMonthYear } from "@/lib/format"
import { firstOfMonth, monthGridDates, shiftIsoDate } from "@/lib/planGroups"
import { cn } from "@/lib/utils"

/** Sidebar mini month calendar: busy-day dots, click jumps Plan's week view
 * to that date (docs/design/ui-guidelines.md's Plan section). */
export function MiniMonthCalendar({
  monthAnchorIso,
  todayIso,
  tasks,
}: {
  monthAnchorIso: string
  todayIso: string
  tasks: TaskPublic[]
}) {
  const month = firstOfMonth(monthAnchorIso)
  const cells = monthGridDates(month)
  const busyDates = new Set(
    tasks.filter((t) => t.due_date && !t.is_completed).map((t) => t.due_date),
  )

  return (
    <SurfaceCard>
      <SurfaceCardHeader
        title={formatMonthYear(`${month}T00:00:00`)}
        trailing={
          // `month` is always the 1st: -1 day lands in the previous month,
          // and +32 (more than any month's length) always lands in the
          // next one — only its "YYYY-MM" prefix is read by firstOfMonth,
          // so the exact day it lands on doesn't matter.
          <div className="flex gap-1">
            <Link
              to="/plan"
              search={{ date: shiftIsoDate(month, -1) }}
              aria-label="Previous month"
              className="flex size-7 items-center justify-center rounded-full bg-rd-surface-subtle text-xs text-rd-ink-2"
            >
              ‹
            </Link>
            <Link
              to="/plan"
              search={{ date: shiftIsoDate(month, 32) }}
              aria-label="Next month"
              className="flex size-7 items-center justify-center rounded-full bg-rd-surface-subtle text-xs text-rd-ink-2"
            >
              ›
            </Link>
          </div>
        }
      />
      <div className="grid grid-cols-7 gap-1 text-center">
        {cells.map((date) => {
          const inMonth = date.slice(0, 7) === month.slice(0, 7)
          const isToday = date === todayIso
          const busy = busyDates.has(date)
          return (
            <Link
              key={date}
              to="/plan"
              search={{ date: date === todayIso ? undefined : date }}
              replace
              aria-label={date}
              className={cn(
                "flex size-8 flex-col items-center justify-center rounded-full text-[11px]",
                inMonth ? "text-rd-ink" : "text-rd-muted/50",
                isToday && "bg-rd-ink text-white",
              )}
            >
              {Number(date.slice(8, 10))}
              <span
                aria-hidden="true"
                className={cn(
                  "mt-0.5 size-1 rounded-full",
                  busy && !isToday
                    ? "bg-rd-plan-accent"
                    : busy
                      ? "bg-white"
                      : "bg-transparent",
                )}
              />
            </Link>
          )
        })}
      </div>
    </SurfaceCard>
  )
}
