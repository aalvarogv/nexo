import * as React from "react"

const MOBILE_BREAKPOINT = 768

// Initialized synchronously from window.innerWidth, not deferred to an
// effect: this is a pure SPA with no SSR, so window is always available at
// first render, and nav components that mount only one of a desktop/mobile
// tree depend on this value being correct on that very first render — a
// deferred-to-undefined default would flash the wrong tree on every load.
function getIsMobile() {
  return window.innerWidth < MOBILE_BREAKPOINT
}

export function useIsMobile() {
  const [isMobile, setIsMobile] = React.useState<boolean>(getIsMobile)

  React.useEffect(() => {
    const mql = window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT - 1}px)`)
    const onChange = () => setIsMobile(getIsMobile())
    mql.addEventListener("change", onChange)
    return () => mql.removeEventListener("change", onChange)
  }, [])

  return isMobile
}
