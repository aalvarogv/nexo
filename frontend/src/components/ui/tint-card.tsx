import type { ReactNode } from "react"

import { cn } from "@/lib/utils"
import { type Section, sectionTintClasses } from "@/lib/sections"

interface TintCardProps {
  /** Which section's tint/strong tokens to use (ADR 0021). */
  section: Section
  children: ReactNode
  className?: string
}

/**
 * The light tint card — one per section page, for a supporting card that
 * should read as "in this section's colour" without the weight of the
 * dark card (ADR 0021, docs/design/ui-guidelines.md §6 "Card mixing").
 */
function TintCard({ section, children, className }: TintCardProps) {
  return (
    <div
      data-slot="tint-card"
      className={cn("flex flex-col gap-1 rounded-3xl p-4 md:p-[22px]", sectionTintClasses(section), className)}
    >
      {children}
    </div>
  )
}

interface TintCardHeaderProps {
  title: ReactNode
  trailing?: ReactNode
}

/** A tint card's title (h2) with an optional right-aligned link or count chip (§6). */
function TintCardHeader({ title, trailing }: TintCardHeaderProps) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h2 className="text-lg font-bold tracking-tight">{title}</h2>
      {trailing}
    </div>
  )
}

export { TintCard, TintCardHeader }
