import { cn } from "@/lib/utils"

/** An agent run's outcome, as shown next to an agent's current status (§6). */
export type RunState = "succeeded" | "failed" | "running" | "dry-run" | "not-run"

const DOT_BASE = "inline-block size-2.5 shrink-0 rounded-full box-border"

const DOT_CLASSES: Record<RunState, string> = {
  succeeded: `${DOT_BASE} bg-rd-status-succeeded`,
  failed: `${DOT_BASE} bg-rd-status-failed`,
  running: `${DOT_BASE} bg-rd-status-running rd-live`,
  "dry-run": `${DOT_BASE} border-[1.5px] border-dashed border-rd-status-dry-run`,
  "not-run": `${DOT_BASE} bg-rd-status-not-run`,
}

export function runStateDotClass(state: RunState): string {
  return DOT_CLASSES[state]
}

interface StatusDotProps {
  state: RunState
  className?: string
}

/** The small live/healthy/failed indicator next to an agent's current status. */
function StatusDot({ state, className }: StatusDotProps) {
  return (
    <span
      data-slot="status-dot"
      className={cn(runStateDotClass(state), className)}
    />
  )
}

export { StatusDot }
