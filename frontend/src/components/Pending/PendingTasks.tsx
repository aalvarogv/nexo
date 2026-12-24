import { Skeleton } from "@/components/ui/skeleton"

const PendingTasks = () => (
  <div className="flex flex-col gap-5">
    <Skeleton className="min-h-[220px] rounded-3xl" />
    <Skeleton className="h-48 rounded-3xl" />
    <Skeleton className="h-32 rounded-3xl" />
  </div>
)

export default PendingTasks
