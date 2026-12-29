import { ArrowRight } from "lucide-react"

import { PriorityControl } from "@/components/Plan/PriorityControl"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useQuickAddTask } from "@/hooks/useQuickAddTask"

/**
 * Plan's only way to add a task (the field-based dialog was removed —
 * docs/design/ui-guidelines.md's Plan section): type things like "dentist
 * tue 16:00" or "gym mon wed fri until 31 jan" and see what it would create
 * before saving, with a priority to pick alongside it (defaults to Medium).
 * Shares its parser and submit logic with Today's Capture card via
 * useQuickAddTask, which never shows the priority control itself.
 */
export function QuickAddTask() {
  const {
    value,
    setValue,
    priority,
    setPriority,
    parsed,
    preview,
    submit,
    isPending,
  } = useQuickAddTask()

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    submit()
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-1.5">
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
      {parsed && (parsed.dueDate || parsed.dueTime || parsed.recurrence) && (
        <p className="text-xs text-muted-foreground pl-1">
          {parsed.title ? `${parsed.title} · ` : ""}
          {preview}
        </p>
      )}
    </form>
  )
}
