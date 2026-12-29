import { createFileRoute } from "@tanstack/react-router"

import { TrainingComingSoon } from "@/components/Training/TrainingComingSoon"

function Training() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Training</h1>
        <p className="text-muted-foreground">
          Your weekly training plan, once Rocky ships
        </p>
      </div>
      <TrainingComingSoon />
    </div>
  )
}

export const Route = createFileRoute("/_layout/training")({
  component: Training,
  head: () => ({ meta: [{ title: "Training - Nexo" }] }),
})
