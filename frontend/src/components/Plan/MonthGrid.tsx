import { Link } from "@tanstack/react-router"

import type { TaskPublic } from "@/client"
import { formatWeekdayShort } from "@/lib/format"
import {
  firstOfMonth,
  monthGridDates,
  tasksForDate,
  weekDates,
} from "@/lib/planGroups"
import { cn } from "@/lib/utils"

/** Plan's Month view: a full calendar grid with each day's due count;
 * clicking a day jumps to Week for that date (docs/design/ui-guidelines.md's
 * Plan section — "List and Month views stay reachable"). */
export function MonthGrid({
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
  const weekdayLabels = weekDates(month).map((date) =>
    formatWeekdayShort(`${date}T00:00:00`),
  )

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-3xl bg-rd-surface p-4 md:p-[22px]">
      <div className="grid shrink-0 grid-cols-7 gap-1 pb-2 text-center text-[11px] font-semibold text-rd-muted">
        {weekdayLabels.map((label, i) => (
          // Weekday headers, Monday first — not a list the owner reorders,
          // so a fixed positional key is fine here.
          <span key={i}>{label}</span>
        ))}
      </div>
      <div className="rd-scroll-thin grid min-h-0 flex-1 auto-rows-min grid-cols-7 gap-1 overflow-y-auto">
        {cells.map((date) => {
          const inMonth = date.slice(0, 7) === month.slice(0, 7)
          const isToday = date === todayIso
          const dueCount = tasksForDate(tasks, date).length
          return (
            <Link
              key={date}
              to="/plan"
              search={{
                date: date === todayIso ? undefined : date,
                view: undefined,
              }}
              className={cn(
                "flex min-h-14 flex-col items-center gap-0.5 rounded-xl py-1.5 text-[12px]",
                inMonth ? "bg-rd-surface-subtle" : "bg-transparent opacity-40",
                isToday && "bg-rd-plan-tint",
              )}
            >
              <span
                className={cn(
                  "font-semibold",
                  isToday ? "text-rd-plan-strong" : "text-rd-ink",
                )}
              >
                {Number(date.slice(8, 10))}
              </span>
              {dueCount > 0 && (
                <span className="rounded-full bg-rd-plan-accent px-1.5 text-[10px] font-semibold text-white">
                  {dueCount}
                </span>
              )}
            </Link>
          )
        })}
      </div>
    </div>
  )
}
