import type { ReactNode } from "react"

import { cn } from "@/lib/utils"
import type { Section } from "@/lib/sections"

interface DarkSectionCardProps {
  /** Which section's accent tints the near-black base (ADR 0021). */
  section: Section
  children: ReactNode
  className?: string
}

/**
 * The near-black card tinted with a section's colour — one per section
 * page, for the card that needs visual weight without being the hero
 * (ADR 0021, docs/design/ui-guidelines.md §6 "Card mixing").
 */
function DarkSectionCard({ section, children, className }: DarkSectionCardProps) {
  return (
    <div
      data-slot="dark-section-card"
      className={cn("flex flex-col gap-1 rounded-3xl p-4 text-white md:p-[22px]", className)}
      style={{
        backgroundColor: `color-mix(in srgb, var(--rd-${section}-accent) 12%, var(--rd-ink) 88%)`,
      }}
    >
      {children}
    </div>
  )
}

interface DarkSectionCardHeaderProps {
  title: ReactNode
  trailing?: ReactNode
}

/** A dark section card's title (h2) with an optional right-aligned link or count chip (§6). */
function DarkSectionCardHeader({ title, trailing }: DarkSectionCardHeaderProps) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h2 className="text-lg font-bold tracking-tight text-white">{title}</h2>
      {trailing}
    </div>
  )
}

export { DarkSectionCard, DarkSectionCardHeader }
