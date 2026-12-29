import { useQuery } from "@tanstack/react-query"
import { useState } from "react"

import { AgentsService } from "@/client"

const KEPT_STORAGE_KEY = "inbox.promotions.kept"

// Per-browser only, same way a dismissed toast or a collapsed section
// would be: "Keep" just hides this sender's row here
// (docs/design/ui-review-decisions.md "Inbox"), nothing to sync anywhere.
function loadKept(): Set<string> {
  try {
    const raw = localStorage.getItem(KEPT_STORAGE_KEY)
    return new Set(raw ? (JSON.parse(raw) as string[]) : [])
  } catch {
    return new Set()
  }
}

function saveKept(kept: Set<string>) {
  try {
    localStorage.setItem(KEPT_STORAGE_KEY, JSON.stringify([...kept]))
  } catch {
    // Storage unavailable (private browsing, quota): "Keep" just won't
    // stick across a reload — not worth surfacing an error for.
  }
}

function promotionsDigestQueryOptions() {
  return {
    queryKey: ["agents", "pat", "mail", "promotions-digest"],
    queryFn: async () => (await AgentsService.readPromotionsDigest()).data,
  }
}

/** Purple-gradient card (issue #61): the last 7 days of Promotions mail,
 * ranked by volume vs. how many the owner actually opened. "Unsubscribe"
 * isn't offered — nothing captures a sender's real List-Unsubscribe link
 * yet (worker/pat_mail_worker.py doesn't read it off the IMAP headers),
 * and a fabricated one is explicitly disallowed. "Keep" just hides a row. */
export function PromotionsDigestCard() {
  const [kept, setKept] = useState(loadKept)
  const { data, isPending, isError, refetch } = useQuery(
    promotionsDigestQueryOptions(),
  )
  const entries = (data ?? []).filter((entry) => !kept.has(entry.sender))

  function keep(sender: string) {
    setKept((prev) => {
      const next = new Set(prev).add(sender)
      saveKept(next)
      return next
    })
  }

  return (
    <div
      className="flex flex-col gap-1 rounded-3xl p-4 text-white md:p-[22px]"
      style={{
        backgroundImage:
          "radial-gradient(60% 55% at 80% 20%, rgba(216, 180, 254, 0.35) 0%, transparent 70%), linear-gradient(135deg, #3b2766 0%, #1a1033 100%)",
      }}
    >
      <h2 className="mb-1 text-lg font-bold tracking-tight">
        Promotions clean-up
      </h2>
      <p className="mb-2 text-sm text-white/70">
        Last 7 days. No automatic unsubscribe yet — only Keep is real.
      </p>
      {isPending ? (
        <div className="h-16 animate-pulse rounded-2xl bg-white/10" />
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm text-white/80">
          <span>Couldn't load this.</span>
          <button
            type="button"
            onClick={() => refetch()}
            className="min-h-11 font-semibold underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      ) : entries.length === 0 ? (
        <p className="text-sm text-white/70">Nothing to clean up this week.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {entries.map((entry) => (
            <li
              key={entry.sender}
              className="flex items-center justify-between gap-3 rounded-2xl bg-white/10 p-3"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold [overflow-wrap:anywhere]">
                  {entry.sender}
                </p>
                <p className="text-xs text-white/70">
                  {entry.count} sent · {entry.opened} opened
                </p>
              </div>
              <button
                type="button"
                onClick={() => keep(entry.sender)}
                className="min-h-9 shrink-0 rounded-full bg-white/15 px-3.5 text-xs font-semibold"
              >
                Keep
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
