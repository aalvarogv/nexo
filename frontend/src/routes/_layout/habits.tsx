import { createFileRoute, redirect } from "@tanstack/react-router"

// Habits moved to Health as part of the navigation redesign (docs/design/ui-guidelines.md).
export const Route = createFileRoute("/_layout/habits")({
  beforeLoad: () => {
    throw redirect({ to: "/health" })
  },
})
