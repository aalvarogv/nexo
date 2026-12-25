import type { KeyboardEvent } from "react"

import { cn } from "@/lib/utils"

interface SegmentedControlOption<T extends string> {
  value: T
  label: string
}

interface SegmentedControlProps<T extends string> {
  /** Accessible name for the group, e.g. "View" for a Grid/Map toggle. */
  label: string
  options: SegmentedControlOption<T>[]
  value: T
  onChange: (value: T) => void
  className?: string
}

/**
 * A pill-shaped toggle between a few options, e.g. Agents' Grid/Map (§6).
 * Implements the WAI-ARIA radiogroup pattern: one roving tab stop, and
 * arrow keys (not just click) move the selection between options.
 */
function SegmentedControl<T extends string>({
  label,
  options,
  value,
  onChange,
  className,
}: SegmentedControlProps<T>) {
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const direction =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0
    if (direction === 0) return
    event.preventDefault()
    const next = options[(index + direction + options.length) % options.length]
    onChange(next.value)
  }

  return (
    <div
      data-slot="segmented-control"
      role="radiogroup"
      aria-label={label}
      className={cn(
        "inline-flex gap-0.5 rounded-full bg-rd-surface-subtle p-1",
        className,
      )}
    >
      {options.map((option, index) => {
        const selected = option.value === value
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(option.value)}
            onKeyDown={(event) => handleKeyDown(event, index)}
            className={cn(
              "h-9 rounded-full px-4 text-[13px] font-medium",
              selected
                ? "bg-rd-ink text-white"
                : "text-rd-ink-2 hover:bg-rd-divider",
            )}
          >
            {option.label}
          </button>
        )
      })}
    </div>
  )
}

export { SegmentedControl }
