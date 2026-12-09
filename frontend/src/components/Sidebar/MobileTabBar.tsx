import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import { Bot, Home, ListChecks, MoreHorizontal } from "lucide-react"

import { useSidebar } from "@/components/ui/sidebar"
import { cn } from "@/lib/utils"

const tabs = [
  { icon: Home, title: "Today", path: "/" },
  { icon: ListChecks, title: "Tasks", path: "/tasks" },
  { icon: Bot, title: "Agents", path: "/agents" },
] as const

// Mobile-only bottom tab bar (see docs/decisions/0004-mobile-navigation.md):
// three permanent destinations plus "More", which reuses the sidebar's own
// mobile Sheet rather than being a separate drawer.
export function MobileTabBar() {
  const { setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname

  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-20 flex border-t bg-background md:hidden"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      {tabs.map((tab) => {
        const isActive = currentPath === tab.path
        return (
          <RouterLink
            key={tab.path}
            to={tab.path}
            className={cn(
              "flex min-h-11 flex-1 flex-col items-center justify-center gap-1 py-2 text-xs font-medium",
              isActive ? "text-primary" : "text-muted-foreground",
            )}
          >
            <tab.icon className="size-5" />
            {tab.title}
          </RouterLink>
        )
      })}
      <button
        type="button"
        onClick={() => setOpenMobile(true)}
        className="flex min-h-11 flex-1 flex-col items-center justify-center gap-1 py-2 text-xs font-medium text-muted-foreground"
      >
        <MoreHorizontal className="size-5" />
        More
      </button>
    </nav>
  )
}
