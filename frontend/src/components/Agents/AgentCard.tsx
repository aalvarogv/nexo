import { Link } from "@tanstack/react-router"

import type { AgentOverviewPublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { formatRelativeTime } from "@/lib/relativeTime"
import { cn } from "@/lib/utils"
import { departmentClasses } from "./departmentColours"

const STATUS_VARIANT = {
  idle: "secondary",
  running: "default",
  paused: "outline",
  error: "destructive",
} as const

function StatusBadge({ status }: { status: string }) {
  const variant =
    STATUS_VARIANT[status as keyof typeof STATUS_VARIANT] ?? "secondary"
  return (
    <Badge variant={variant} className="capitalize">
      {status}
    </Badge>
  )
}

interface AgentCardProps {
  agent: AgentOverviewPublic
  departmentColour: string
}

export function AgentCard({ agent, departmentColour }: AgentCardProps) {
  const styles = departmentClasses(departmentColour)

  return (
    <Link
      to="/agents/$agentId"
      params={{ agentId: agent.id }}
      className={cn(
        "flex flex-col gap-2 rounded-2xl bg-card p-4",
        "border-l-4 dark:border-l-0",
        styles.border,
        styles.wash,
        styles.fill,
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className={cn("font-medium", "dark:text-domain-fill-foreground")}>
          {agent.name}
        </span>
        <StatusBadge status={agent.status} />
      </div>
      {agent.current_step && (
        <p
          className={cn(
            "text-sm text-muted-foreground",
            "dark:text-domain-fill-foreground/70",
          )}
        >
          {agent.current_step}
        </p>
      )}
      <div
        className={cn(
          "flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground",
          "dark:text-domain-fill-foreground/70",
        )}
      >
        <span>
          Last run:{" "}
          {agent.last_run_at
            ? `${formatRelativeTime(agent.last_run_at)} (${agent.last_run_status})`
            : "never"}
        </span>
        <span>
          Next run:{" "}
          {agent.next_run_at ? formatRelativeTime(agent.next_run_at) : "—"}
        </span>
        {agent.success_rate_7d !== null && (
          <span>7d success: {Math.round(agent.success_rate_7d * 100)}%</span>
        )}
      </div>
    </Link>
  )
}

export function AgentCardSkeleton() {
  return (
    <div className="flex flex-col gap-2 rounded-2xl bg-card p-4">
      <div className="flex items-center justify-between">
        <Skeleton className="h-5 w-32" />
        <Skeleton className="h-5 w-16 rounded-full" />
      </div>
      <Skeleton className="h-4 w-48" />
    </div>
  )
}
