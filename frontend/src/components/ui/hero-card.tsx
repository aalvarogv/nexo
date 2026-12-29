import type { ReactNode } from "react"

import { cn } from "@/lib/utils"
import { type GradientSection, sectionGradient } from "@/lib/sections"

interface HeroCardProps {
  /** Which section's gradient to use (docs/design/ui-guidelines.md §3). */
  section: GradientSection
  /** Small pill label in the top-left, e.g. "Your day" or "Now". */
  kicker: string
  /** Small text in the top-right, e.g. "Updated 09:12". */
  meta?: string
  children: ReactNode
  className?: string
}

/** The large gradient card used at the top of Today and Agents (§6). */
function HeroCard({ section, kicker, meta, children, className }: HeroCardProps) {
  return (
    <section
      data-slot="hero-card"
      className={cn(
        "flex min-h-[190px] flex-col gap-[18px] rounded-[22px] p-[18px] text-white md:rounded-3xl md:p-[26px] desk:max-h-[200px]",
        className,
      )}
      style={{ backgroundImage: sectionGradient(section) }}
    >
      <div className="flex items-center justify-between">
        <span className="rounded-full bg-white/18 px-3 py-1.5 text-[13px] font-semibold">
          {kicker}
        </span>
        {meta ? <span className="text-[13px] text-white/85">{meta}</span> : null}
      </div>
      {children}
    </section>
  )
}

export { HeroCard }
