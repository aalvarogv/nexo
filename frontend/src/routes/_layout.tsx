import {
  createFileRoute,
  Outlet,
  redirect,
  useLocation,
} from "@tanstack/react-router"
import { BottomNav } from "@/components/Nav/BottomNav"
import { CaptureFab } from "@/components/Nav/CaptureFab"
import { CommandPalette } from "@/components/Nav/CommandPalette"
import { MobileHeader } from "@/components/Nav/MobileHeader"
import { QuickActionRail } from "@/components/Nav/QuickActionRail"
import { TopNav } from "@/components/Nav/TopNav"
import { isLoggedIn } from "@/hooks/useAuth"
import { useIsMobile } from "@/hooks/useMobile"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  const { pathname } = useLocation()
  // Renders exactly one header/nav tree at a time (not both, toggled by
  // CSS): two mounted trees would duplicate every interactive control's
  // test id and accessible name, breaking strict-mode queries and, more
  // importantly, leaving invisible duplicate controls in the tab order.
  const isMobile = useIsMobile()

  return (
    <div className="min-h-screen bg-rd-canvas px-5 pt-5 pb-28 md:px-7 md:pb-12">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-5">
        {isMobile ? <MobileHeader /> : <TopNav />}
        <div className="flex items-start gap-4.5">
          {isMobile ? null : <QuickActionRail />}
          <main className="min-w-0 flex-1">
            <div
              key={pathname}
              className="animate-in fade-in-0 slide-in-from-bottom-1 duration-200"
            >
              <Outlet />
            </div>
          </main>
        </div>
      </div>
      {isMobile ? (
        <>
          <CaptureFab />
          <BottomNav />
        </>
      ) : null}
      <CommandPalette />
    </div>
  )
}
