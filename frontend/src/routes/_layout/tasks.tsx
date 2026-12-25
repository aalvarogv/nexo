import { createFileRoute, redirect } from "@tanstack/react-router"

// Tasks moved to Plan as part of the navigation redesign (docs/design/ui-guidelines.md).
export const Route = createFileRoute("/_layout/tasks")({
  beforeLoad: () => {
    throw redirect({ to: "/plan" })
  },
})
