import type { CSSProperties } from "react"

import { cn } from "@/lib/utils"

/** An agent run's outcome, as shown in the Agents run grid (§6). */
export type RunState = "succeeded" | "failed" | "running" | "dry-run" | "not-run"

const CELL_BASE = "inline-block size-4 rounded-[5px] box-border"

const CELL_CLASSES: Record<RunState, string> = {
  succeeded: `${CELL_BASE} bg-rd-status-succeeded`,
  failed: `${CELL_BASE} bg-rd-status-failed`,
  running: `${CELL_BASE} bg-rd-status-running`,
  "dry-run": `${CELL_BASE} border-[1.5px] border-dashed border-rd-status-dry-run`,
  "not-run": `${CELL_BASE} bg-rd-status-not-run`,
}

/** A failed run gets a white inset ring so it stands out from the grid. */
const FAILED_CELL_STYLE: CSSProperties = {
  boxShadow: "inset 0 0 0 4px var(--rd-surface)",
}

export function runStateCellClass(state: RunState): string {
  return CELL_CLASSES[state]
}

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

interface StatusCellProps {
  state: RunState
  className?: string
}

/** One square in an agent's run-history grid. */
function StatusCell({ state, className }: StatusCellProps) {
  return (
    <span
      data-slot="status-cell"
      className={cn(runStateCellClass(state), className)}
      style={state === "failed" ? FAILED_CELL_STYLE : undefined}
    />
  )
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

export { StatusCell, StatusDot }
