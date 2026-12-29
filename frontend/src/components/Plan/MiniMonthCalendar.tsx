import { Link } from "@tanstack/react-router"

import type { TaskPublic } from "@/client"
import { formatMonthYear } from "@/lib/format"
import {
  firstOfMonth,
  monthGridDates,
  shiftIsoDate,
  startOfWeek,
} from "@/lib/planGroups"
import { cn } from "@/lib/utils"

/** Sidebar mini month calendar: busy-day dots, the week currently shown in
 * the board highlighted, click jumps Plan's week view to that date
 * (docs/design/ui-review-decisions.md fix pass, "Plan"). A dark navy
 * gradient card, distinct from Plan's own blue (not one of the page's
 * card-mixing slots — a fixed, deliberately different treatment). */
export function MiniMonthCalendar({
  monthAnchorIso,
  todayIso,
  selectedIso,
  tasks,
}: {
  monthAnchorIso: string
  todayIso: string
  selectedIso: string
  tasks: TaskPublic[]
}) {
  const month = firstOfMonth(monthAnchorIso)
  const cells = monthGridDates(month)
  const currentWeekStart = startOfWeek(selectedIso)
  const busyDates = new Set(
    tasks.filter((t) => t.due_date && !t.is_completed).map((t) => t.due_date),
  )

  return (
    <div
      data-slot="mini-month-calendar"
      className="flex w-full max-w-[260px] flex-col gap-1 rounded-3xl p-4 text-white"
      style={{
        backgroundImage: "linear-gradient(160deg, #1E2A4D 0%, #0A0F1E 100%)",
      }}
    >
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="text-sm font-bold tracking-tight">
          {formatMonthYear(`${month}T00:00:00`)}
        </h2>
        <div className="flex gap-1">
          {/* `month` is always the 1st: -1 day lands in the previous
           * month, +32 (more than any month's length) always lands in the
           * next one — only its "YYYY-MM" prefix is read by firstOfMonth,
           * so the exact day it lands on doesn't matter. */}
          <Link
            to="/plan"
            search={{ date: shiftIsoDate(month, -1) }}
            aria-label="Previous month"
            className="flex size-7 items-center justify-center rounded-full bg-white/10 text-xs text-white/80"
          >
            ‹
          </Link>
          <Link
            to="/plan"
            search={{ date: shiftIsoDate(month, 32) }}
            aria-label="Next month"
            className="flex size-7 items-center justify-center rounded-full bg-white/10 text-xs text-white/80"
          >
            ›
          </Link>
        </div>
      </div>
      <div className="grid grid-cols-7 gap-y-0.5 text-center">
        {cells.map((date) => {
          const inMonth = date.slice(0, 7) === month.slice(0, 7)
          const isToday = date === todayIso
          const inCurrentWeek = startOfWeek(date) === currentWeekStart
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
                inMonth ? "text-white" : "text-white/30",
                inCurrentWeek && !isToday && "bg-white/12",
                isToday && "bg-rd-plan-accent text-white",
              )}
            >
              {Number(date.slice(8, 10))}
              <span
                aria-hidden="true"
                className={cn(
                  "mt-0.5 size-1 rounded-full",
                  busy ? "bg-rd-training-accent" : "bg-transparent",
                )}
              />
            </Link>
          )
        })}
      </div>
    </div>
  )
}
