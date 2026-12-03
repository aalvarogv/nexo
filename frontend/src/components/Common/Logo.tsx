import { Link } from "@tanstack/react-router"

import { cn } from "@/lib/utils"
import icon from "/icons/icon-192.png"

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
  const iconImg = (
    <img
      src={icon}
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
