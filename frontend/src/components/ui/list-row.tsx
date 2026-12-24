import type { ReactNode } from "react"

import { cn } from "@/lib/utils"

interface ListRowProps {
  leading?: ReactNode
  title: ReactNode
  subtitle?: ReactNode
  trailing?: ReactNode
  className?: string
}

/** A single row inside a card's list (overnight digest, tasks, habits — §6). */
function ListRow({ leading, title, subtitle, trailing, className }: ListRowProps) {
  return (
    <div
      data-slot="list-row"
      className={cn(
        "flex min-h-[50px] items-center gap-3 border-t border-rd-divider",
        className,
      )}
    >
      {leading}
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium text-rd-ink">{title}</div>
        {subtitle ? (
          <div className="text-[13px] leading-[1.4] text-rd-muted">
            {subtitle}
          </div>
        ) : null}
      </div>
      {trailing}
    </div>
  )
}

export { ListRow }
