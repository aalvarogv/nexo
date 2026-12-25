import { Link as RouterLink, useRouterState } from "@tanstack/react-router"

import { BOTTOM_NAV_ITEMS } from "@/components/Nav/nav-items"
import { sectionAccentClasses } from "@/lib/sections"
import { cn } from "@/lib/utils"

/** The phone floating bottom bar (§4): the 5 permanent sections. */
function BottomNav() {
  const { location } = useRouterState()

  return (
    <nav
      aria-label="Sections"
      className="fixed inset-x-3 bottom-5 z-20 flex h-17 items-center justify-between rounded-full bg-rd-surface px-1.5 shadow-lg"
      style={{
        paddingBottom: "env(safe-area-inset-bottom)",
        bottom: "calc(1.25rem + env(safe-area-inset-bottom))",
      }}
    >
      {BOTTOM_NAV_ITEMS.map((item) => {
        const isActive = location.pathname === item.path
        return (
          <RouterLink
            key={item.path}
            to={item.path}
            className={cn(
              "flex h-14 flex-1 flex-col items-center justify-center gap-1 rounded-full text-[11px] font-semibold",
              isActive ? "bg-rd-ink text-white" : "text-rd-ink-2",
            )}
          >
            <span
              className={cn(
                "size-1.5 rounded-full",
                sectionAccentClasses(item.section),
              )}
            />
            {item.title}
          </RouterLink>
        )
      })}
    </nav>
  )
}

export { BottomNav }
