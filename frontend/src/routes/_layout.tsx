import {
  createFileRoute,
  Outlet,
  redirect,
  useLocation,
} from "@tanstack/react-router"

import { NotificationBell } from "@/components/Agents/NotificationBell"
import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import { MobileTabBar } from "@/components/Sidebar/MobileTabBar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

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

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-2 border-b bg-background px-4">
          <SidebarTrigger className="-ml-1 hidden text-muted-foreground md:flex" />
          <NotificationBell className="ml-auto" />
        </header>
        <main className="flex-1 p-6 pb-20 md:p-8 md:pb-8">
          <div
            key={pathname}
            className="mx-auto max-w-7xl animate-in fade-in-0 slide-in-from-bottom-1 duration-200"
          >
            <Outlet />
          </div>
        </main>
        <Footer />
        <MobileTabBar />
      </SidebarInset>
    </SidebarProvider>
  )
}
