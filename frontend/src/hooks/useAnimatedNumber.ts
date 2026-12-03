import { useEffect, useRef, useState } from "react"

const DURATION_MS = 250

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches
}

/** Tweens `value` from its previous render to the new one; snaps on mount and when reduced motion is requested. */
export function useAnimatedNumber(value: number) {
  const [displayed, setDisplayed] = useState(value)
  const fromRef = useRef(value)

  useEffect(() => {
    const from = fromRef.current
    if (from === value || prefersReducedMotion()) {
      fromRef.current = value
      setDisplayed(value)
      return
    }

    const start = performance.now()
    let frame: number

    const step = (now: number) => {
      const progress = Math.min((now - start) / DURATION_MS, 1)
      const eased = 1 - (1 - progress) ** 3
      setDisplayed(Math.round(from + (value - from) * eased))
      if (progress < 1) {
        frame = requestAnimationFrame(step)
      } else {
        fromRef.current = value
      }
    }

    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [value])

  return displayed
}
