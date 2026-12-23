import { useEffect, useState } from "react"

/**
 * The current time, re-rendering every `intervalMs` while `enabled`, and
 * right away when the page becomes visible again (mobile browsers suspend
 * timers in the background, so the last tick can be minutes old).
 */
export function useNow(intervalMs: number, enabled = true): Date {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    if (!enabled) return
    const tick = () => setNow(new Date())
    // Catch up straight away: while disabled, `now` may have gone stale.
    tick()
    const id = window.setInterval(tick, intervalMs)
    const onVisible = () => {
      if (document.visibilityState === "visible") tick()
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      window.clearInterval(id)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [intervalMs, enabled])

  return now
}
