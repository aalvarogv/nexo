import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/_layout/inbox")({
  component: Inbox,
  head: () => ({ meta: [{ title: "Inbox - Nexo" }] }),
})

function Inbox() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Inbox</h1>
        <p className="text-muted-foreground">Mail sorted and drafted by Pat</p>
      </div>
      <p className="text-sm text-muted-foreground">
        Not built yet. Pat's drafts are still reviewed from Agents → Approvals.
      </p>
    </div>
  )
}
