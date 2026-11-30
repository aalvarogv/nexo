import { useQueryErrorResetBoundary } from "@tanstack/react-query"
import { TriangleAlert } from "lucide-react"
import type { ReactNode } from "react"
import { ErrorBoundary } from "react-error-boundary"

import { Button } from "@/components/ui/button"

function QueryErrorFallback({
  resetErrorBoundary,
}: {
  resetErrorBoundary: () => void
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-2xl border p-4 text-center">
      <TriangleAlert className="size-5 text-destructive" />
      <p className="text-sm text-muted-foreground">
        Couldn't load this. Please try again.
      </p>
      <Button size="sm" variant="outline" onClick={resetErrorBoundary}>
        Retry
      </Button>
    </div>
  )
}

export function QueryErrorCard({ children }: { children: ReactNode }) {
  const { reset } = useQueryErrorResetBoundary()

  return (
    <ErrorBoundary onReset={reset} FallbackComponent={QueryErrorFallback}>
      {children}
    </ErrorBoundary>
  )
}
