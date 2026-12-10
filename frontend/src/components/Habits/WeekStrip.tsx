import type { HabitDayPublic } from "@/client"
import { cn } from "@/lib/utils"

interface WeekStripProps {
  days: HabitDayPublic[]
}

// Oldest to newest, filled for a done day — see ui-guidelines.md "HabitList".
export function WeekStrip({ days }: WeekStripProps) {
  return (
    <div className="flex gap-1" aria-hidden="true">
      {days.map((day) => (
        <span
          key={day.date}
          className={cn(
            "size-2.5 rounded-sm",
            day.done ? "bg-domain-habits" : "bg-muted",
          )}
        />
      ))}
    </div>
  )
}
