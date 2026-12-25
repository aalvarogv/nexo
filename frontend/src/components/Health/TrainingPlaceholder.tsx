import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"

// Rocky (training plans) and Baymax's readiness signal are both future
// work. Nothing here is computed from real data yet, so this says so
// plainly instead of showing an invented score.
export function TrainingPlaceholder() {
  return (
    <SurfaceCard className="lg:w-[320px] lg:flex-none">
      <SurfaceCardHeader title="Training this week" />
      <p className="text-sm text-rd-muted">
        Rocky isn't built yet. Once it ships, this card will turn your readiness
        and the week's weather into a training plan.
      </p>
    </SurfaceCard>
  )
}
