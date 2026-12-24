import { createFileRoute, redirect } from "@tanstack/react-router"

// Applications moved to Work as part of the navigation redesign (docs/design/ui-guidelines.md).
export const Route = createFileRoute("/_layout/applications/$applicationId")({
  beforeLoad: ({ params }) => {
    throw redirect({
      to: "/work/$applicationId",
      params: { applicationId: params.applicationId },
    })
  },
})
