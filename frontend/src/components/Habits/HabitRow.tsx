import { useMutation, useQueryClient } from "@tanstack/react-query"
import { RefreshCw } from "lucide-react"
import { useState } from "react"

import type { HabitWithProgressPublic } from "@/client"
import { HabitsService } from "@/client"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { HabitActionsMenu } from "./HabitActionsMenu"
import { WeekStrip } from "./WeekStrip"

interface HabitRowProps {
  habit: HabitWithProgressPublic
}

export function HabitRow({ habit }: HabitRowProps) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const [value, setValue] = useState(habit.today?.value?.toString() ?? "")

  const mutation = useMutation({
    mutationFn: (body: { done?: boolean; value?: number }) =>
      HabitsService.checkInHabit({ path: { id: habit.id }, body }),
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["habits"] })
    },
  })

  const commitValue = () => {
    const parsed = Number(value)
    if (value === "" || Number.isNaN(parsed) || parsed === habit.today?.value) {
      return
    }
    mutation.mutate({ value: parsed })
  }

  return (
    <div className="flex flex-col gap-1.5" data-testid="habit-row">
      <div className="flex items-center gap-3">
        <div className="flex shrink-0 items-center gap-1.5">
          {habit.type === "boolean" ? (
            <Checkbox
              checked={habit.today?.done ?? false}
              onCheckedChange={(checked) =>
                mutation.mutate({ done: checked === true })
              }
              aria-label={`Check in "${habit.name}"`}
            />
          ) : (
            <>
              <Input
                type="number"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                onBlur={commitValue}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault()
                    commitValue()
                  }
                }}
                placeholder="0"
                className="h-8 w-16"
                aria-label={`Log ${habit.unit ?? ""} for "${habit.name}"`}
              />
              <span className="whitespace-nowrap text-xs text-muted-foreground">
                / {habit.target} {habit.unit}
              </span>
            </>
          )}
          {habit.auto_fill_source && (
            <RefreshCw
              className="size-3.5 text-muted-foreground"
              aria-label="Auto-filled by Baymax"
            />
          )}
        </div>
        <span className="flex-1 truncate text-sm">{habit.name}</span>
        <HabitActionsMenu habit={habit} />
      </div>
      <div className="flex items-center justify-between pl-1">
        <span className="text-xs text-muted-foreground">
          {habit.best_streak > 0 &&
            `${habit.current_streak} day streak · best ${habit.best_streak}`}
        </span>
        <WeekStrip days={habit.recent_days} />
      </div>
    </div>
  )
}
