import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"

export type Item = {
  icon: LucideIcon
  title: string
  path: string
  // e.g. pending approvals on "Agents"; hidden when 0/undefined.
  badge?: number
  badgeLabel?: string
}

interface MainProps {
  items: Item[]
}

export function Main({ items }: MainProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  return (
    <SidebarGroup>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const isActive = currentPath === item.path

            return (
              <SidebarMenuItem key={item.title}>
                <SidebarMenuButton
                  tooltip={item.title}
                  isActive={isActive}
                  asChild
                >
                  <RouterLink to={item.path} onClick={handleMenuClick}>
                    <item.icon />
                    <span>{item.title}</span>
                    {/* Read as part of the link ("Agents, 3 pending
                        approvals"); the visual badge below is hidden from
                        assistive tech. */}
                    {item.badge && item.badgeLabel ? (
                      <span className="sr-only">, {item.badgeLabel}</span>
                    ) : null}
                  </RouterLink>
                </SidebarMenuButton>
                {item.badge ? (
                  <SidebarMenuBadge
                    data-testid={`nav-badge-${item.title}`}
                    aria-hidden="true"
                  >
                    {item.badge > 9 ? "9+" : item.badge}
                  </SidebarMenuBadge>
                ) : null}
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
