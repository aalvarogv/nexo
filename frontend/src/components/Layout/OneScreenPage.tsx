import type { ComponentProps, ReactNode } from "react"

import { cn } from "@/lib/utils"

interface OneScreenPageProps {
  title: ReactNode
  subline?: ReactNode
  controls?: ReactNode
  children: ReactNode
  /** Grid template (columns/rows/gaps) for the area below the title row —
   * per page, since each section's layout differs. Only the height-filling
   * mechanics here are shared (docs/design/ui-review-decisions.md,
   * foundations). */
  gridClassName?: string
}

/**
 * Desktop shell used by every section: header + a one-line title row + a
 * grid that fills the rest of the viewport with no page scroll, from
 * `desk:` (1200px) up. Below that the page stacks and scrolls as before —
 * only the `desk:` variants here change anything.
 */
function OneScreenPage({
  title,
  subline,
  controls,
  children,
  gridClassName,
}: OneScreenPageProps) {
  return (
    <div className="flex flex-col gap-3.5 desk:h-full desk:min-h-0 desk:gap-4">
      <div className="flex shrink-0 items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[30px] font-bold tracking-[-0.02em] text-rd-ink desk:text-[40px]">
            {title}
          </h1>
          {subline ? <p className="text-sm text-rd-muted">{subline}</p> : null}
        </div>
        {controls ? (
          <div className="flex shrink-0 items-center gap-2">{controls}</div>
        ) : null}
      </div>
      <div
        className={cn(
          "flex flex-col gap-3.5 desk:min-h-0 desk:flex-1 desk:grid desk:gap-[18px]",
          gridClassName,
        )}
      >
        {children}
      </div>
    </div>
  )
}

interface ScrollCardProps extends Omit<ComponentProps<"div">, "className"> {
  children: ReactNode
  className?: string
  /** Pinned above the scrolling body, e.g. a `SurfaceCardHeader`. */
  header?: ReactNode
  bodyClassName?: string
}

/** A card whose own body scrolls once its content outgrows it — the card's
 * outer box never grows (the one-screen rule). `header` stays visible while
 * `children` scrolls underneath it. Any other div prop (e.g. `data-testid`)
 * forwards straight onto the root element, as `SurfaceCard` already does. */
function ScrollCard({
  children,
  className,
  header,
  bodyClassName,
  ...rest
}: ScrollCardProps) {
  return (
    <div
      data-slot="scroll-card"
      className={cn(
        "flex min-h-0 flex-col overflow-hidden rounded-3xl bg-rd-surface",
        className,
      )}
      {...rest}
    >
      {header ? (
        <div className="shrink-0 px-4 pt-4 md:px-[22px] md:pt-[22px]">
          {header}
        </div>
      ) : null}
      <div
        className={cn(
          "rd-scroll-thin min-h-0 flex-1 overflow-y-auto px-4 pb-4 md:px-[22px] md:pb-[22px]",
          bodyClassName,
        )}
      >
        {children}
      </div>
    </div>
  )
}

export { OneScreenPage, ScrollCard }
