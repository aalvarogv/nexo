import {
  priorityIcon,
  priorityLabel,
  TASK_PRIORITIES,
} from "@/lib/taskPriority"

/** Small legend for the priority left-border colours on a task card —
 * shape, not just colour, carries the meaning (guidelines §8), and this
 * spells out what each shape/colour stands for. */
export function PriorityLegend() {
  return (
    <div
      aria-hidden="true"
      className="flex shrink-0 items-center justify-center gap-3 px-1 text-[11px] text-rd-muted"
    >
      {TASK_PRIORITIES.map((priority) => {
        const Icon = priorityIcon(priority)
        return (
          <span key={priority} className="flex items-center gap-1">
            <Icon className="size-3" />
            {priorityLabel(priority)}
          </span>
        )
      })}
    </div>
  )
}
