import { useNavigate } from "@tanstack/react-router"
import { useEffect, useMemo, useState } from "react"

import { NAV_ITEMS } from "@/components/Nav/nav-items"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import useAuth from "@/hooks/useAuth"
import { sectionAccentClasses } from "@/lib/sections"
import { cn } from "@/lib/utils"

interface PaletteItem {
  label: string
  path: string
  /** A dot in the matching section colour; omitted for actions with none. */
  dotClassName?: string
}

/** Ctrl/Cmd+K: jump to any section or create a task (docs/design/ui-guidelines.md §4). */
function CommandPalette() {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState("")
  const navigate = useNavigate()
  const { user } = useAuth()

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key === "k") {
        event.preventDefault()
        setOpen((isOpen) => !isOpen)
      }
    }
    document.addEventListener("keydown", onKeyDown)
    return () => document.removeEventListener("keydown", onKeyDown)
  }, [])

  const items = useMemo((): PaletteItem[] => {
    const sectionItems = NAV_ITEMS.map((item) => ({
      label: item.title,
      path: item.path,
      dotClassName: sectionAccentClasses(item.section),
    }))
    const extra: PaletteItem[] = [
      { label: "Create a task", path: "/plan" },
      { label: "Settings", path: "/settings" },
    ]
    if (user?.is_superuser) {
      extra.push({ label: "Admin", path: "/admin" })
    }
    return [...sectionItems, ...extra]
  }, [user])

  const matches = items.filter((item) =>
    item.label.toLowerCase().includes(query.trim().toLowerCase()),
  )

  function go(path: string) {
    setOpen(false)
    setQuery("")
    navigate({ to: path })
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (!next) setQuery("")
      }}
    >
      <DialogContent className="gap-3 p-4">
        <DialogHeader>
          <DialogTitle>Jump to</DialogTitle>
          <DialogDescription>
            Jump to any section, or create a task.
          </DialogDescription>
        </DialogHeader>
        <Input
          autoFocus
          placeholder="Search..."
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <ul className="flex flex-col gap-0.5">
          {matches.map((item) => (
            <li key={item.path + item.label}>
              <button
                type="button"
                onClick={() => go(item.path)}
                className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm hover:bg-rd-divider"
              >
                {item.dotClassName ? (
                  <span
                    className={cn("size-1.75 rounded-full", item.dotClassName)}
                  />
                ) : null}
                {item.label}
              </button>
            </li>
          ))}
          {matches.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted-foreground">
              No matches.
            </li>
          ) : null}
        </ul>
      </DialogContent>
    </Dialog>
  )
}

export { CommandPalette }
