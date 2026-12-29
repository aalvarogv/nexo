import { TintCard, TintCardHeader } from "@/components/ui/tint-card"

// Rocky (Block 13, not started) is what fills this in — see ADR 0022.
// Nothing here is computed from real data yet, so it says so plainly
// instead of showing an invented plan.
export function TrainingComingSoon() {
  return (
    <TintCard section="training">
      <TintCardHeader title="Coming soon: your training calendar" />
      <p className="text-sm text-rd-ink-2">
        Rocky isn't built yet. Once it ships, this page will turn your readiness
        and the week's weather into a training plan.
      </p>
    </TintCard>
  )
}
