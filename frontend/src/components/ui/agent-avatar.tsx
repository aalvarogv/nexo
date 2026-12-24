import { cn } from "@/lib/utils"
import { type Section, sectionTintClasses } from "@/lib/sections"

interface AgentAvatarProps {
  /** The agent's or section's display name; only its first letter is shown. */
  name: string
  section: Section
  size?: "sm" | "md" | "lg"
  className?: string
}

const SIZE_CLASSES = {
  sm: "size-9 text-[13px]",
  md: "size-10 text-sm",
  lg: "size-11 text-base",
} as const

/** A circular initial avatar tinted by section, used for agents (§6). */
function AgentAvatar({ name, section, size = "md", className }: AgentAvatarProps) {
  return (
    <span
      data-slot="agent-avatar"
      aria-hidden="true"
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full font-bold",
        SIZE_CLASSES[size],
        sectionTintClasses(section),
        className,
      )}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  )
}

export { AgentAvatar }
