import { createFileRoute } from "@tanstack/react-router"
import { Suspense } from "react"

import {
  ApplicationDetail,
  ApplicationDetailFallback,
} from "@/components/Applications/ApplicationDetail"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"

export const Route = createFileRoute("/_layout/applications/$applicationId")({
  component: ApplicationPage,
  head: () => ({ meta: [{ title: "Application - Nexo" }] }),
})

function ApplicationPage() {
  const { applicationId } = Route.useParams()
  return (
    <QueryErrorCard>
      <Suspense fallback={<ApplicationDetailFallback />}>
        <ApplicationDetail key={applicationId} applicationId={applicationId} />
      </Suspense>
    </QueryErrorCard>
  )
}
