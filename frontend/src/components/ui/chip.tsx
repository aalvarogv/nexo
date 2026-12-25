import type { ReactNode } from "react"

import { cn } from "@/lib/utils"
import { type Section, sectionTintClasses } from "@/lib/sections"

interface ChipProps {
  /** Omit for a neutral chip (e.g. a "Personal" task, §6). */
  section?: Section
  children: ReactNode
  className?: string
}

/** A small tinted pill tag, e.g. a task's section or a capture preview (§6). */
function Chip({ section, children, className }: ChipProps) {
  return (
    <span
      data-slot="chip"
      className={cn(
        "inline-flex items-center whitespace-nowrap rounded-full px-3 py-1.5 text-xs font-semibold",
        section ? sectionTintClasses(section) : "bg-rd-divider text-rd-ink-2",
        className,
      )}
    >
      {children}
    </span>
  )
}

export { Chip }
