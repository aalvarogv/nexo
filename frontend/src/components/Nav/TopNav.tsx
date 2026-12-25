import { Link as RouterLink, useRouterState } from "@tanstack/react-router"

import { NotificationBell } from "@/components/Agents/NotificationBell"
import { NAV_ITEMS } from "@/components/Nav/nav-items"
import { UserMenu } from "@/components/Nav/UserMenu"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"
import { sectionAccentClasses } from "@/lib/sections"
import { cn } from "@/lib/utils"

/** The desktop header's pill-shaped section nav (§4). */
function TopNav() {
  const { location } = useRouterState()
  const { count: pendingApprovals } = usePendingApprovals()

  return (
    <header className="flex items-center justify-between gap-3.5">
      <RouterLink
        to="/"
        className="flex h-12 items-center gap-2.5 rounded-full bg-rd-surface py-0 pr-4 pl-1.5"
      >
        <span className="flex size-9 items-center justify-center rounded-full bg-rd-today-accent font-bold text-white">
          N
        </span>
        <span className="font-bold text-rd-ink">Nexo</span>
      </RouterLink>

      <nav
        aria-label="Sections"
        className="flex flex-wrap gap-0.5 rounded-full bg-rd-surface p-1.25"
      >
        {NAV_ITEMS.map((item) => {
          const isActive = location.pathname === item.path
          const badge = item.title === "Agents" ? pendingApprovals : 0
          return (
            <RouterLink
              key={item.path}
              to={item.path}
              className={cn(
                "relative inline-flex h-10 items-center gap-2 rounded-full px-4 text-sm font-medium",
                isActive ? "bg-rd-ink text-white" : "text-rd-ink-2",
              )}
            >
              <span
                className={cn(
                  "size-1.75 rounded-full",
                  sectionAccentClasses(item.section),
                )}
              />
              {item.title}
              {badge > 0 ? (
                <>
                  <span className="sr-only">
                    , {badge} pending approval{badge === 1 ? "" : "s"}
                  </span>
                  <span
                    data-testid={`nav-badge-${item.title}`}
                    aria-hidden="true"
                    className="flex h-5 min-w-5 items-center justify-center rounded-full bg-rd-today-accent px-1 text-[11px] font-semibold text-white"
                  >
                    {badge > 9 ? "9+" : badge}
                  </span>
                </>
              ) : null}
            </RouterLink>
          )
        })}
      </nav>

      <div className="flex items-center gap-2.5">
        <NotificationBell />
        <UserMenu />
      </div>
    </header>
  )
}

export { TopNav }
