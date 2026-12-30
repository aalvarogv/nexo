import { useSuspenseQuery } from "@tanstack/react-query"
import { useMemo } from "react"

import type { AgentTimelineBlockPublic } from "@/client"
import { AgentsService } from "@/client"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { formatTime } from "@/lib/format"
import { cn } from "@/lib/utils"

function timelineQueryOptions() {
  return {
    queryKey: ["agents", "timeline"],
    queryFn: async () => (await AgentsService.readAgentTimeline()).data,
    // Runs happen all day; a 2-minute poll is enough for an overview card.
    refetchInterval: 2 * 60 * 1000,
  }
}

const KIND_CLASSES: Record<AgentTimelineBlockPublic["kind"], string> = {
  cloud: "bg-rd-agents-accent",
  local_worker: "bg-emerald-400",
  failed: "bg-rd-status-failed",
  planned: "border border-dashed border-white/40 bg-transparent",
}

const KIND_LABELS: Record<AgentTimelineBlockPublic["kind"], string> = {
  cloud: "cloud",
  local_worker: "your PC",
  failed: "failed",
  planned: "planned",
}

const MINUTES_IN_DAY = 24 * 60
// The agent-name column and the gap before the bar track (w-[92px] gap-3).
const TRACK_LABEL_PX = 92
const TRACK_GAP_PX = 12
const TRACK_OFFSET_PX = TRACK_LABEL_PX + TRACK_GAP_PX

function minutesSinceMidnight(iso: string): number {
  const d = new Date(iso)
  return d.getHours() * 60 + d.getMinutes()
}

/**
 * The now-line sits in the same `.relative` box as the bar tracks, but
 * that box is as wide as the whole row (label column included), while
 * each bar's own `left`/`width` percentages are relative to its own
 * narrower track (the row's width minus the label column and gap). A
 * plain `calc(92px + 12px + N%)` used N% of the *whole* row, drifting the
 * line right of where a run ending "now" actually renders — worse later
 * in the day. This scales the percentage down to the track's own share
 * of the row first.
 */
export function nowLineLeft(nowPercent: number): string {
  return `calc(${TRACK_OFFSET_PX}px + (100% - ${TRACK_OFFSET_PX}px) * ${nowPercent / 100})`
}

/**
 * One row per agent, blocks placed along a 00:00-24:00 axis for every run
 * that happened today, plus a dashed outline for what's still planned and
 * a now-line — replaces the overview's old 7-day run grid and hand-offs
 * map (docs/design/ui-review-decisions.md, Agents section).
 */
function TodaysTimeline() {
  const { data } = useSuspenseQuery(timelineQueryOptions())

  const rows = useMemo(() => {
    const byAgent = new Map<
      string,
      { name: string; blocks: typeof data.blocks }
    >()
    for (const block of data.blocks) {
      const existing = byAgent.get(block.agent_id)
      if (existing) {
        existing.blocks.push(block)
      } else {
        byAgent.set(block.agent_id, { name: block.agent_name, blocks: [block] })
      }
    }
    return Array.from(byAgent.entries()).sort((a, b) =>
      a[1].name.localeCompare(b[1].name),
    )
  }, [data.blocks])

  const nowPercent = (minutesSinceMidnight(data.now) / MINUTES_IN_DAY) * 100

  return (
    <DarkSectionCard section="agents">
      <DarkSectionCardHeader title="Today's timeline" />
      {rows.length === 0 ? (
        <p className="py-4 text-sm text-white/70">
          No runs and nothing planned for today yet.
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex justify-between text-[11px] text-white/50">
            <span>00:00</span>
            <span>12:00</span>
            <span>24:00</span>
          </div>
          {/* Capped and scrollable: the row count tracks how many agents
              ran or are planned today, so it can't be left to grow the
              card past the one-screen budget. */}
          <div className="rd-scroll-thin relative max-h-24 overflow-y-auto pr-1">
            <div className="flex flex-col gap-2.5">
              {rows.map(([agentId, { name, blocks }]) => (
                <div key={agentId} className="flex items-center gap-3">
                  {/* Plain text, not a link: the Agents list right below
                      already links to this same agent by name, and a
                      second "Meteo" link here made name-based locators
                      elsewhere on this page ambiguous. */}
                  <span className="w-[92px] shrink-0 truncate text-[13px] font-medium text-white">
                    {name}
                  </span>
                  <div className="relative h-5 flex-1 rounded-md bg-white/10">
                    {blocks.map((block) => {
                      const startPct =
                        (minutesSinceMidnight(block.started_at) /
                          MINUTES_IN_DAY) *
                        100
                      const endMinutes = block.finished_at
                        ? minutesSinceMidnight(block.finished_at)
                        : minutesSinceMidnight(block.started_at) + 10
                      const widthPct = Math.max(
                        1,
                        ((endMinutes - minutesSinceMidnight(block.started_at)) /
                          MINUTES_IN_DAY) *
                          100,
                      )
                      const title = `${block.label} · ${formatTime(block.started_at)}${
                        block.finished_at
                          ? ` – ${formatTime(block.finished_at)}`
                          : ""
                      }`
                      return (
                        <span
                          key={`${block.run_id}-${block.started_at}`}
                          data-run-id={block.run_id}
                          role="img"
                          title={title}
                          aria-label={`${name}: ${title}`}
                          className={cn(
                            "absolute top-0 h-full rounded-md",
                            KIND_CLASSES[block.kind],
                          )}
                          style={{
                            left: `${startPct}%`,
                            width: `${widthPct}%`,
                          }}
                        />
                      )
                    })}
                  </div>
                </div>
              ))}
            </div>
            <div
              aria-hidden="true"
              data-testid="timeline-now-line"
              className="absolute top-0 bottom-0 w-px bg-white/70"
              style={{ left: nowLineLeft(nowPercent) }}
            />
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-white/60">
            {(["cloud", "local_worker", "failed", "planned"] as const).map(
              (kind) => (
                <span key={kind} className="flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className={cn("size-2.5 rounded-sm", KIND_CLASSES[kind])}
                  />
                  {KIND_LABELS[kind]}
                </span>
              ),
            )}
          </div>
        </div>
      )}
    </DarkSectionCard>
  )
}

export { TodaysTimeline }
