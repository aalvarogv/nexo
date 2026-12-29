import { ArrowRight } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useQuickAddTask } from "@/hooks/useQuickAddTask"

/**
 * A single-line alternative to the full Add Task dialog: type things like
 * "dentist tue 16:00" or "gym mon wed fri until 31 jan" and see what it
 * would create before saving. Shares its parser and submit logic with
 * Today's Capture card via useQuickAddTask (docs/design/ui-guidelines.md's
 * "Quick add" section documents the supported syntax).
 */
export function QuickAddTask() {
  const { value, setValue, parsed, preview, submit, isPending } =
    useQuickAddTask()

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault()
    submit()
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-1.5">
      <div className="flex gap-2">
        <Input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Quick add — e.g. dentist tue 16:00, gym mon wed fri"
          aria-label="Quick add a task"
        />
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
