import type { AgentHandoffPublic } from "@/client"
import { handoffWhat } from "@/lib/agentHealth"

interface HandoffsRowProps {
  handoffs: AgentHandoffPublic[]
}

/** "Pat → Florentino: 3 job emails" pills, from real AgentMessage counts. */
export function HandoffsRow({ handoffs }: HandoffsRowProps) {
  if (handoffs.length === 0) return null

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-rd-divider pt-3.5">
      <span className="mr-1 text-sm font-semibold text-rd-ink">
        Hand-offs, last 24h
      </span>
      {handoffs.map((h) => (
        <span
          key={`${h.from_agent}→${h.to_agent}:${h.event_type}`}
          className="inline-flex items-center gap-1.5 rounded-full bg-rd-divider px-3 py-1.5 text-[13px] text-rd-ink"
        >
          <b className="font-semibold">{h.from_agent}</b>
          <span aria-hidden="true">→</span>
          <b className="font-semibold">{h.to_agent}</b>
          <span className="text-rd-muted">
            {handoffWhat(h.event_type, h.count)}
          </span>
        </span>
      ))}
    </div>
  )
}
