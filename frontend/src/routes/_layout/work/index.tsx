import { createFileRoute } from "@tanstack/react-router"

import { ApplicationList } from "@/components/Applications/ApplicationList"

export const Route = createFileRoute("/_layout/work/")({
  component: Applications,
  head: () => ({ meta: [{ title: "Work - Nexo" }] }),
})

function Applications() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Work</h1>
        <p className="text-muted-foreground">
          Your job applications, tracked with Florentino
        </p>
      </div>
      <ApplicationList />
    </div>
  )
}
