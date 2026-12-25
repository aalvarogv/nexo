import { CaptureForm } from "@/components/Today/CaptureForm"
import { SurfaceCard } from "@/components/ui/surface-card"

export function CaptureCard() {
  return (
    <SurfaceCard className="gap-3">
      <h2 className="text-lg font-bold tracking-tight text-rd-ink">Capture</h2>
      <CaptureForm />
    </SurfaceCard>
  )
}
