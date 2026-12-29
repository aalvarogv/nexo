import { ChevronDown, ChevronsUp, Minus } from "lucide-react"

// The backend's `Task.priority` is a plain `str` column (TASK_PRIORITIES in
// app/models.py), so the generated client types it as `string | undefined`
// — this is the one place that narrows it back to the three real values.
export type TaskPriority = "high" | "medium" | "low"

export const TASK_PRIORITIES: readonly TaskPriority[] = [
  "high",
  "medium",
  "low",
]

/** A task's raw `priority` is optional in the generated type (it has a
 * server-side default) and could in principle hold an older/unknown value
 * — always read it through this rather than casting directly. */
export function normalisePriority(priority?: string | null): TaskPriority {
  return priority === "high" || priority === "low" ? priority : "medium"
}

const LABELS: Record<TaskPriority, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
}

// Never colour alone (guidelines §8): each priority also gets its own icon.
const ICONS: Record<TaskPriority, typeof ChevronsUp> = {
  high: ChevronsUp,
  medium: Minus,
  low: ChevronDown,
}

const BORDER_CLASSES: Record<TaskPriority, string> = {
  high: "border-l-rd-today-accent",
  medium: "border-l-rd-work-accent",
  low: "border-l-rd-border-strong",
}

const CHIP_CLASSES: Record<TaskPriority, string> = {
  high: "bg-rd-today-tint text-rd-today-strong",
  medium: "bg-rd-work-tint text-rd-work-strong",
  low: "bg-rd-divider text-rd-ink-2",
}

export function priorityLabel(priority: TaskPriority): string {
  return LABELS[priority]
}

export function priorityIcon(priority: TaskPriority): typeof ChevronsUp {
  return ICONS[priority]
}

/** Left-border colour for a Plan task card (`border-l-4 ${priorityBorderClass(p)}`). */
export function priorityBorderClass(priority: TaskPriority): string {
  return BORDER_CLASSES[priority]
}

/** Background + text for the priority chip. */
export function priorityChipClasses(priority: TaskPriority): string {
  return CHIP_CLASSES[priority]
}
