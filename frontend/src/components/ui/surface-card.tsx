import type { ComponentProps, ReactNode } from "react"

import { cn } from "@/lib/utils"

type SurfaceCardProps = ComponentProps<"div">

/** The plain white card used across bento layouts: no border, no resting
 * shadow (§5). Forwards any other div prop (e.g. the drag-and-drop handlers
 * Plan's NoDateList uses as a drop target) straight onto the root element. */
function SurfaceCard({ children, className, ...rest }: SurfaceCardProps) {
  return (
    <div
      data-slot="surface-card"
      className={cn(
        "flex flex-col gap-1 rounded-3xl bg-rd-surface p-4 md:p-[22px]",
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
}

interface SurfaceCardHeaderProps {
  title: ReactNode
  trailing?: ReactNode
}

/** A card's title (h2) with an optional right-aligned link or count chip (§6). */
function SurfaceCardHeader({ title, trailing }: SurfaceCardHeaderProps) {
  return (
    <div className="mb-2 flex items-center justify-between gap-3">
      <h2 className="text-lg font-bold tracking-tight text-rd-ink">{title}</h2>
      {trailing}
    </div>
  )
}

export { SurfaceCard, SurfaceCardHeader }
