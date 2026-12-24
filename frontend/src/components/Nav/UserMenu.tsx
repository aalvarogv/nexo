import { Link as RouterLink } from "@tanstack/react-router"
import { LogOut, Settings, Users } from "lucide-react"
import { FaGithub, FaLinkedinIn } from "react-icons/fa"

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import { cn } from "@/lib/utils"
import { getInitials } from "@/utils"

interface UserMenuProps {
  /** Avatar only, no name text — for the phone header (§4). */
  compact?: boolean
}

/** The header's user chip (§6 "agent avatar" pattern, applied to the owner). */
function UserMenu({ compact = false }: UserMenuProps) {
  const { user, logout } = useAuth()

  if (!user) return null

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        data-testid="user-menu"
        className={cn(
          "flex h-11 items-center gap-2.5 rounded-full bg-rd-surface py-0",
          compact ? "pr-0 pl-0" : "pr-4 pl-1.5",
        )}
      >
        <span
          className={cn(
            "flex shrink-0 items-center justify-center rounded-full bg-rd-ink text-[13px] font-semibold text-white",
            compact ? "size-11" : "size-9",
          )}
        >
          {getInitials(user.full_name || "User")}
        </span>
        {compact ? null : (
          <span className="text-sm font-semibold text-rd-ink">
            {user.full_name}
          </span>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8}>
        <DropdownMenuLabel className="truncate">{user.email}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <RouterLink to="/settings">
            <Settings />
            Settings
          </RouterLink>
        </DropdownMenuItem>
        {user.is_superuser ? (
          <DropdownMenuItem asChild>
            <RouterLink to="/admin">
              <Users />
              Admin
            </RouterLink>
          </DropdownMenuItem>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <a
            href="https://github.com/aalvarogv"
            target="_blank"
            rel="noopener noreferrer"
          >
            <FaGithub />
            GitHub
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <a
            href="https://www.linkedin.com/in/aalvarogv"
            target="_blank"
            rel="noopener noreferrer"
          >
            <FaLinkedinIn />
            LinkedIn
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => logout()}>
          <LogOut />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export { UserMenu }
