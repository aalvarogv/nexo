import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { AgentsService, type JobApplicationPublic } from "@/client"
import { ApplicationList } from "@/components/Applications/ApplicationList"
import { CheckinCard } from "@/components/Mourinho/CheckinCard"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { CompanyNewsCard } from "@/components/Work/CompanyNewsCard"
import { ContentPlanCard } from "@/components/Work/ContentPlanCard"
import { IndustryNewsCard } from "@/components/Work/IndustryNewsCard"
import { NewOffersList } from "@/components/Work/NewOffersList"
import { SkillsDemandCard } from "@/components/Work/SkillsDemandCard"
import { WorkHero } from "@/components/Work/WorkHero"

function topOfferQueryOptions() {
  return {
    queryKey: ["agents", "florentino", "offers", "top"],
    queryFn: async () =>
      (await AgentsService.readOffers({ query: { status: "new", limit: 1 } }))
        .data,
  }
}

// A small, separate read just to pick which tracked application's news to
// spotlight — ApplicationList below manages its own (filtered, paginated)
// fetch of the full list.
function spotlightQueryOptions() {
  return {
    queryKey: ["applications", "spotlight"],
    queryFn: async () =>
      (await AgentsService.readApplications({ query: { limit: 20 } })).data,
  }
}

// Interview-stage applications are the most worth a look right now; next,
// whichever application was touched most recently (the applications list
// is already sorted newest-updated-first).
function pickSpotlight(applications: JobApplicationPublic[] | undefined) {
  if (!applications) return undefined
  return (
    applications.find((a) => a.status === "interview") ??
    applications.find((a) => a.status === "applied") ??
    applications[0]
  )
}

function Work() {
  const {
    data: topOffers,
    isPending: isTopOfferPending,
    isError: isTopOfferError,
    refetch: refetchTopOffer,
  } = useQuery(topOfferQueryOptions())
  const {
    data: applications,
    isPending: isApplicationsPending,
    isError: isApplicationsError,
    refetch: refetchApplications,
  } = useQuery(spotlightQueryOptions())
  const topOffer = topOffers?.data[0]
  const spotlight = pickSpotlight(applications?.data)

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Work</h1>
        <p className="text-muted-foreground">
          Job offers and applications, tracked with Florentino
        </p>
      </div>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        <div className="min-w-0 flex-1">
          <WorkHero
            offer={topOffer}
            isPending={isTopOfferPending}
            isError={isTopOfferError}
            onRetry={refetchTopOffer}
          />
        </div>
        <NewOffersList skip={topOffer?.id} />
      </div>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        <CheckinCard />
        <SkillsDemandCard />
      </div>
      <div className="flex flex-col gap-5 lg:flex-row lg:items-stretch">
        <CompanyNewsCard
          application={spotlight}
          isPending={isApplicationsPending}
          isError={isApplicationsError}
          onRetry={refetchApplications}
        />
        <ContentPlanCard />
      </div>
      <IndustryNewsCard />
      <SurfaceCard>
        <SurfaceCardHeader title="Applications" />
        <ApplicationList />
      </SurfaceCard>
    </div>
  )
}

export const Route = createFileRoute("/_layout/work/")({
  component: Work,
  head: () => ({ meta: [{ title: "Work - Nexo" }] }),
})
