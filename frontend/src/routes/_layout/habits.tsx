import { createFileRoute } from "@tanstack/react-router"

import { HabitList } from "@/components/Habits/HabitList"

export const Route = createFileRoute("/_layout/habits")({
  component: Habits,
  head: () => ({
    meta: [
      {
        title: "Habits - Nexo",
      },
    ],
  }),
})

function Habits() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Habits</h1>
        <p className="text-muted-foreground">Track your daily habits</p>
      </div>
      <HabitList />
    </div>
  )
}
