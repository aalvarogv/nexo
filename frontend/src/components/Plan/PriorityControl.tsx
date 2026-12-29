import { SegmentedControl } from "@/components/ui/segmented-control"
import {
  priorityLabel,
  TASK_PRIORITIES,
  type TaskPriority,
} from "@/lib/taskPriority"

/** The segmented High/Medium/Low control next to natural-language add
 * (docs/design/ui-guidelines.md's Plan section) and in the Selected task
 * panel — built on the project's own SegmentedControl (§6 "Segmented
 * control"). */
export function PriorityControl({
  value,
  onChange,
}: {
  value: TaskPriority
  onChange: (priority: TaskPriority) => void
}) {
  return (
    <SegmentedControl
      label="Priority"
      value={value}
      onChange={onChange}
      options={TASK_PRIORITIES.map((priority) => ({
        value: priority,
        label: priorityLabel(priority),
      }))}
    />
  )
}
