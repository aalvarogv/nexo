import { useQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { z } from "zod"

import { AgentsService, type JobApplicationPublic } from "@/client"
import { ApplicationList } from "@/components/Applications/ApplicationList"
import { OneScreenPage, ScrollCard } from "@/components/Layout/OneScreenPage"
import { CheckinCard } from "@/components/Mourinho/CheckinCard"
import { SegmentedControl } from "@/components/ui/segmented-control"
import { SurfaceCardHeader } from "@/components/ui/surface-card"
import { CompanyNewsCard } from "@/components/Work/CompanyNewsCard"
import { ContentPlanCard } from "@/components/Work/ContentPlanCard"
import { NewOffersList } from "@/components/Work/NewOffersList"
import { SkillsDemandCard } from "@/components/Work/SkillsDemandCard"
import { WorkHero } from "@/components/Work/WorkHero"

const WORK_VIEWS = ["jobs", "brand"] as const
type WorkView = (typeof WORK_VIEWS)[number]

const searchSchema = z.object({
  view: z.enum(WORK_VIEWS).optional().catch(undefined),
})

export const Route = createFileRoute("/_layout/work/")({
  component: Work,
  validateSearch: searchSchema,
  head: () => ({ meta: [{ title: "Work - Nexo" }] }),
})

const VIEW_LABELS: Record<WorkView, string> = {
  jobs: "Jobs",
  brand: "Brand",
}

function ViewSwitcher({ view }: { view: WorkView }) {
  const navigate = useNavigate({ from: "/work/" })
  return (
    <SegmentedControl
      label="Work view"
      value={view}
      onChange={(next) =>
        navigate({
          search: (prev) => ({
            ...prev,
            view: next === "jobs" ? undefined : next,
          }),
          replace: true,
        })
      }
      options={WORK_VIEWS.map((candidate) => ({
        value: candidate,
        label: VIEW_LABELS[candidate],
      }))}
    />
  )
}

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

function JobsView() {
  const {
    data: topOffers,
    isPending: isTopOfferPending,
    isError: isTopOfferError,
    refetch: refetchTopOffer,
  } = useQuery(topOfferQueryOptions())
  const topOffer = topOffers?.data[0]

  return (
    <>
      <div className="flex shrink-0 flex-col gap-3.5 lg:flex-row lg:items-stretch">
        <div className="min-w-0 flex-1" data-testid="work-hero">
          <WorkHero
            offer={topOffer}
            isPending={isTopOfferPending}
            isError={isTopOfferError}
            onRetry={refetchTopOffer}
          />
        </div>
        <div data-testid="new-offers">
          <NewOffersList skip={topOffer?.id} />
        </div>
      </div>
      <div className="grid min-h-0 grid-cols-1 gap-3.5 desk:grid-cols-[1fr_320px]">
        <ScrollCard
          header={<SurfaceCardHeader title="Applications" />}
          data-testid="applications-board"
        >
          <ApplicationList />
        </ScrollCard>
        <div data-testid="skills-demand" className="flex min-h-0 flex-col">
          <SkillsDemandCard />
        </div>
      </div>
    </>
  )
}

function BrandView() {
  const {
    data: applications,
    isPending: isApplicationsPending,
    isError: isApplicationsError,
    refetch: refetchApplications,
  } = useQuery(spotlightQueryOptions())
  const spotlight = pickSpotlight(applications?.data)

  return (
    <>
      <div className="flex shrink-0 flex-col gap-3.5 lg:flex-row lg:items-stretch">
        <div data-testid="checkin-card" className="lg:flex-1">
          <CheckinCard className="h-full" />
        </div>
        <div data-testid="content-plan">
          <ContentPlanCard />
        </div>
      </div>
      <div data-testid="company-news" className="flex min-h-0 flex-col">
        <CompanyNewsCard
          application={spotlight}
          isPending={isApplicationsPending}
          isError={isApplicationsError}
          onRetry={refetchApplications}
          className="min-h-0 flex-1"
        />
      </div>
    </>
  )
}

function Work() {
  const { view } = Route.useSearch()
  const activeView = view ?? "jobs"

  return (
    <OneScreenPage
      title="Work"
      subline={
        activeView === "jobs"
          ? "Job offers and applications, tracked with Florentino"
          : "Content and check-ins with Mourinho"
      }
      controls={<ViewSwitcher view={activeView} />}
      gridClassName="desk:grid-rows-[auto_minmax(0,1fr)]"
    >
      {activeView === "jobs" ? <JobsView /> : <BrandView />}
    </OneScreenPage>
  )
}
