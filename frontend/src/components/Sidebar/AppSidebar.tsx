import { Bot, Briefcase, Home, ListChecks, Users } from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"
import { pluralize } from "@/lib/plural"
import { type Item, Main } from "./Main"
import { User } from "./User"

const baseItems: Item[] = [
  { icon: Home, title: "Today", path: "/" },
  { icon: ListChecks, title: "Tasks", path: "/tasks" },
  { icon: Bot, title: "Agents", path: "/agents" },
  { icon: Briefcase, title: "Applications", path: "/applications" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { count: pendingApprovals } = usePendingApprovals()

  const navItems = baseItems.map((item) =>
    item.path === "/agents"
      ? {
          ...item,
          badge: pendingApprovals,
          badgeLabel: pluralize(pendingApprovals, "pending approval"),
        }
      : item,
  )
  const items = currentUser?.is_superuser
    ? [...navItems, { icon: Users, title: "Admin", path: "/admin" }]
    : navItems

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
