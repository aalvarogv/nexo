import { ArrowRight } from "lucide-react"

import { PriorityControl } from "@/components/Plan/PriorityControl"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useQuickAddTask } from "@/hooks/useQuickAddTask"
import { formatLoadDuration } from "@/lib/planGroups"
import { describeDate, describeRecurrence } from "@/lib/quickAddParser"
import { priorityChipClasses, priorityLabel } from "@/lib/taskPriority"
import { cn } from "@/lib/utils"

/**
 * Plan's only way to add a task (the field-based dialog was removed —
 * docs/design/ui-guidelines.md's Plan section): type things like "dentist
 * tue 16:00" or "gym mon wed fri until 31 jan" and see what it would create
 * before saving, with a priority to pick alongside it (defaults to Medium).
 * Shares its parser and submit logic with Today's Capture card via
 * useQuickAddTask, which never shows the priority control itself. While
 * typing, a "Nexo understood" chip row previews each field it picked out
 * (docs/design/ui-review-decisions.md fix pass, "Plan") — there's no parser
 * yet for a #tag or a "Link to email" match, so those two chips never
 * appear; a recurrence chip is shown instead when the text describes one,
 * since that preview already existed and dropping it would be a real loss
 * of information, not just a smaller chip row.
 */
export function QuickAddTask() {
  const { value, setValue, priority, setPriority, parsed, submit, isPending } =
    useQuickAddTask()

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    submit()
  }

  const todayIso = new Date().toISOString().slice(0, 10)
  const dateTimeChip = parsed?.dueDate
    ? [describeDate(parsed.dueDate, todayIso), parsed.dueTime]
        .filter(Boolean)
        .join(" · ")
    : undefined

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <Input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Quick add — e.g. dentist tue 16:00, gym mon wed fri"
          aria-label="Quick add a task"
          className="min-w-48 flex-1"
        />
        <PriorityControl value={priority} onChange={setPriority} />
        <Button
          type="submit"
          size="icon"
          variant="outline"
          disabled={!value.trim() || isPending}
          aria-label="Submit quick add"
        >
          <ArrowRight />
        </Button>
      </div>
      {parsed && (
        <div className="flex flex-wrap items-center gap-1.5 pl-1">
          <span className="text-xs font-medium text-rd-muted">
            Nexo understood:
          </span>
          {parsed.title && (
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {parsed.title}
            </span>
          )}
          {dateTimeChip && (
            <span className="rounded-full bg-rd-plan-tint px-2.5 py-1 text-xs font-semibold text-rd-plan-strong">
              {dateTimeChip}
            </span>
          )}
          {parsed.durationMinutes && (
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {formatLoadDuration(parsed.durationMinutes)}
            </span>
          )}
          {parsed.recurrence && (
            <span className="rounded-full bg-rd-divider px-2.5 py-1 text-xs font-semibold text-rd-ink-2">
              {describeRecurrence(parsed.recurrence)}
            </span>
          )}
          <span
            className={cn(
              "rounded-full px-2.5 py-1 text-xs font-semibold",
              priorityChipClasses(priority),
            )}
          >
            {priorityLabel(priority)}
          </span>
        </div>
      )}
    </form>
  )
}
