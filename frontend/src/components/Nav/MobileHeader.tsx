import { Link as RouterLink } from "@tanstack/react-router"
import { Bot, Dumbbell } from "lucide-react"

import { UserMenu } from "@/components/Nav/UserMenu"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"

/**
 * The phone header (§4): logo, Training, Agents, and the user menu. No
 * search or notifications bell on phone, matching TodayM.dc.html. The
 * header icon area holds two icons since ADR 0022 (Training has no signal
 * of its own yet, so it gets no badge, unlike Agents' approvals dot).
 * Agents' dot uses pending approvals as its signal — the nearest existing
 * proxy for "something in Agents needs you" — rather than a literal
 * agent-failed state, which nothing currently computes.
 */
function MobileHeader() {
  const { count: pendingApprovals } = usePendingApprovals()

  return (
    <header className="flex items-center justify-between">
      <RouterLink to="/" className="flex items-center gap-2" aria-label="Today">
        <span className="flex size-8.5 items-center justify-center rounded-full bg-rd-today-accent text-sm font-bold text-white">
          N
        </span>
        <span className="font-bold text-rd-ink">Nexo</span>
      </RouterLink>
      <div className="flex items-center gap-2">
        <RouterLink
          to="/training"
          aria-label="Training"
          className="flex size-11 items-center justify-center rounded-full bg-rd-surface"
        >
          <Dumbbell className="size-4.5 text-rd-ink" aria-hidden="true" />
        </RouterLink>
        <RouterLink
          to="/agents"
          aria-label="Agents control room"
          className="relative flex size-11 items-center justify-center rounded-full bg-rd-surface"
        >
          <Bot className="size-4.5 text-rd-ink" aria-hidden="true" />
          {pendingApprovals > 0 ? (
            <span
              data-testid="header-badge-Agents"
              className="absolute top-2 right-2 size-2 rounded-full border-2 border-rd-surface bg-rd-today-accent"
            />
          ) : null}
        </RouterLink>
        <UserMenu compact />
      </div>
    </header>
  )
}

export { MobileHeader }
