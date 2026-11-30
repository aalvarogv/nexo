import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { ListChecks } from "lucide-react"
import { Suspense } from "react"

import { TasksService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import PendingTasks from "@/components/Pending/PendingTasks"
import AddTask from "@/components/Tasks/AddTask"
import { columns } from "@/components/Tasks/columns"

function getTasksQueryOptions() {
  return {
    queryFn: async () =>
      (await TasksService.readTasks({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["tasks"],
  }
}

export const Route = createFileRoute("/_layout/tasks")({
  component: Tasks,
  head: () => ({
    meta: [
      {
        title: "Tasks - Nexo",
      },
    ],
  }),
})

function TasksTableContent() {
  const { data: tasks } = useSuspenseQuery(getTasksQueryOptions())

  if (tasks.data.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <ListChecks className="h-8 w-8 text-muted-foreground" />
        </div>
        <h3 className="text-lg font-semibold">You don't have any tasks yet</h3>
        <p className="text-muted-foreground">Add a new task to get started</p>
      </div>
    )
  }

  return <DataTable columns={columns} data={tasks.data} />
}

function TasksTable() {
  return (
    <QueryErrorCard>
      <Suspense fallback={<PendingTasks />}>
        <TasksTableContent />
      </Suspense>
    </QueryErrorCard>
  )
}

function Tasks() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Tasks</h1>
          <p className="text-muted-foreground">Create and manage your tasks</p>
        </div>
        <AddTask />
      </div>
      <TasksTable />
    </div>
  )
}
