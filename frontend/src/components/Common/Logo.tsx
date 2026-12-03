import { Link } from "@tanstack/react-router"

import { useTheme } from "@/components/theme-provider"
import { cn } from "@/lib/utils"
import badge from "/icons/icon-192.png"
import mark from "/icons/nexo-mark.svg"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const { resolvedTheme } = useTheme()
  const isDark = resolvedTheme === "dark"

  // The badge PNG carries its own opaque background, so on light theme it
  // reads as a self-contained tile. The mark SVG has no background and is
  // tuned to glow against a dark page, so it blends in on dark theme instead
  // of showing a mismatched edge.
  const iconImg = (
    <img
      src={isDark ? mark : badge}
      alt="Nexo"
      className={cn(
        variant === "icon" ? "size-5" : "h-6 w-auto",
        "rounded-md",
        className,
      )}
    />
  )

  const content =
    variant === "icon" ? (
      iconImg
    ) : variant === "responsive" ? (
      <span className="flex items-center gap-2">
        {iconImg}
        <span className="font-semibold tracking-tight group-data-[collapsible=icon]:hidden">
          Nexo
        </span>
      </span>
    ) : (
      <span className="flex items-center gap-3">
        {iconImg}
        <span className="text-2xl font-semibold tracking-tight">Nexo</span>
      </span>
    )

  if (!asLink) {
    return content
  }

  return <Link to="/">{content}</Link>
}
