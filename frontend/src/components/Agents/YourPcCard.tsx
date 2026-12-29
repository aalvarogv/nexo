import { useLocalWorkerStatus } from "@/hooks/useLocalWorkerStatus"
import { formatRelativeTime } from "@/lib/format"
import { cn } from "@/lib/utils"

// Its own raspberry gradient, distinct from the generic Agents section
// gradient — docs/design/ui-review-decisions.md names it explicitly, the
// same way Work's and Inbox's cards name their own colours rather than
// following ADR 0021's generic one-dark/one-tint default.
const RASPBERRY_GRADIENT = "linear-gradient(135deg, #C2255C 0%, #6E1438 100%)"

/**
 * Online/offline, queue and the 18h offline rule for the owner's own
 * machine, which is what actually runs private LLM jobs and Pat's Gmail
 * writes (docs/decisions/0011-local-worker.md). "Last heartbeat", a
 * literal Ollama-process check and a worker count aren't tracked by
 * anything today — shown as "Not tracked yet" rather than invented.
 */
function YourPcCard() {
  // Unlike other callers of this hook, always enabled: this card's whole
  // job is to show the local worker's status on the control room, not
  // only while something else is waiting on it.
  const { data: status, isPending } = useLocalWorkerStatus(true)

  const offline = status?.offline ?? false
  const queueLength = status?.queue_length ?? 0
  const missed = status?.missed_runs_last_7_days ?? 0

  return (
    <section
      data-slot="your-pc-card"
      className="flex min-h-[220px] flex-col gap-4 rounded-3xl p-[18px] text-white md:rounded-3xl md:p-[26px]"
      style={{ backgroundImage: RASPBERRY_GRADIENT }}
    >
      <div className="flex items-center justify-between">
        <span className="rounded-full bg-white/18 px-3 py-1.5 text-[13px] font-semibold">
          Your PC
        </span>
        <span
          className={cn(
            "flex items-center gap-1.5 text-[13px] font-medium",
            offline ? "text-amber-200" : "text-white/90",
          )}
        >
          <span
            aria-hidden="true"
            className={cn(
              "size-2 rounded-full",
              offline ? "bg-amber-300" : "bg-emerald-300",
            )}
          />
          {isPending ? "Checking…" : offline ? "Offline" : "Online"}
        </span>
      </div>

      {!isPending && status?.pending_since && (
        <p className="text-sm text-white/85">
          Oldest waiting job since {formatRelativeTime(status.pending_since)}
        </p>
      )}

      <dl className="mt-auto grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <div>
          <dt className="text-white/70">Queue</dt>
          <dd className="font-semibold">
            {queueLength} job{queueLength === 1 ? "" : "s"}
          </dd>
        </div>
        <div>
          <dt className="text-white/70">Missed runs, 7 days</dt>
          <dd className="font-semibold">{missed}</dd>
        </div>
        <div>
          <dt className="text-white/70">Ollama status</dt>
          <dd className="font-semibold text-white/60">Not tracked yet</dd>
        </div>
        <div>
          <dt className="text-white/70">Workers</dt>
          <dd className="font-semibold text-white/60">Not tracked yet</dd>
        </div>
      </dl>
    </section>
  )
}

export { YourPcCard }
