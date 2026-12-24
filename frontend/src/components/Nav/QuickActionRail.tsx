import { Link as RouterLink } from "@tanstack/react-router"
import { CheckSquare, ListChecks, Settings as SettingsIcon } from "lucide-react"

const RAIL_ITEMS = [
  { label: "Add task", path: "/plan", icon: CheckSquare },
  // "All approvals", not "Approvals": an agent's own page links to its
  // own filtered approvals as plain "Approvals" (or "Approvals (N
  // pending)") — a matching name here would collide with it.
  { label: "All approvals", path: "/agents/approvals", icon: ListChecks },
  { label: "Settings", path: "/settings", icon: SettingsIcon },
] as const

/**
 * The desktop quick-action rail (§4), to the left of the page content.
 * A "Capture" action belongs here too, once Today ships the real capture
 * box it would open — deferred until that box exists, rather than linking
 * it to a feature that isn't built yet.
 */
function QuickActionRail() {
  return (
    <nav
      aria-label="Quick actions"
      className="sticky top-24 flex flex-none flex-col gap-1.5 rounded-full bg-rd-surface p-1.25"
    >
      {RAIL_ITEMS.map((item) => (
        <RouterLink
          key={item.path}
          to={item.path}
          aria-label={item.label}
          className="flex size-11 items-center justify-center rounded-full text-rd-ink-2 hover:bg-rd-divider"
        >
          <item.icon className="size-4.5" aria-hidden="true" />
        </RouterLink>
      ))}
    </nav>
  )
}

export { QuickActionRail }
