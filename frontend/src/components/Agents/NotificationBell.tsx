import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { Bell } from "lucide-react"

import { AgentsService } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { formatRelativeTime } from "@/lib/relativeTime"
import { cn } from "@/lib/utils"

const NOTIFICATIONS_QUERY_KEY = ["agents", "notifications"]

function notificationsQueryOptions() {
  return {
    queryKey: NOTIFICATIONS_QUERY_KEY,
    queryFn: async () =>
      (await AgentsService.readNotifications({ query: { limit: 10 } })).data,
    refetchInterval: 60_000,
  }
}

export function NotificationBell({ className }: { className?: string }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { data } = useQuery(notificationsQueryOptions())

  const markRead = useMutation({
    mutationFn: (notificationId: string) =>
      AgentsService.markNotificationRead({
        path: { notification_id: notificationId },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: NOTIFICATIONS_QUERY_KEY })
    },
  })

  const unreadCount = data?.unread_count ?? 0
  const notifications = data?.data ?? []

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className={cn("relative text-muted-foreground", className)}
          aria-label="Notifications"
        >
          <Bell className="size-5" />
          {unreadCount > 0 && (
            <Badge
              data-testid="unread-count"
              className="absolute -right-1 -top-1 size-5 justify-center p-0 text-[10px]"
            >
              {unreadCount > 9 ? "9+" : unreadCount}
            </Badge>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel>Notifications</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {notifications.length === 0 && (
          <p className="px-2 py-4 text-center text-sm text-muted-foreground">
            No notifications yet
          </p>
        )}
        {notifications.map((notification) => (
          <DropdownMenuItem
            key={notification.id}
            onSelect={(event) => {
              if (!notification.read_at) {
                markRead.mutate(notification.id)
              }
              if (notification.approval_id) {
                // Let the menu close and jump to the approval it announces.
                navigate({
                  to: "/agents/approvals",
                  search: { approval: notification.approval_id },
                })
                return
              }
              event.preventDefault()
            }}
            className="flex flex-col items-start gap-0.5 whitespace-normal"
          >
            <div className="flex w-full items-center gap-2">
              {!notification.read_at && (
                <span
                  data-testid="unread-dot"
                  className="size-1.5 shrink-0 rounded-full bg-primary"
                />
              )}
              <span className="font-medium">{notification.title}</span>
            </div>
            <span className="text-xs text-muted-foreground">
              {notification.body}
            </span>
            <span className="text-xs text-muted-foreground">
              {formatRelativeTime(notification.created_at)}
            </span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
