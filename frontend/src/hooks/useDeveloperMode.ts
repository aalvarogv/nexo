import * as React from "react"

const STORAGE_KEY = "nexo:developer-mode"

function readStoredValue(): boolean {
  return localStorage.getItem(STORAGE_KEY) === "true"
}

/**
 * A local, per-device preference (not a user setting on the server — it's
 * purely a display choice, nothing reads it to decide what data to send)
 * that gates the technical agent details (raw schedule/config/autonomy,
 * raw run output, the dry run/live switch) behind an explicit opt-in.
 */
export function useDeveloperMode() {
  const [enabled, setEnabledState] = React.useState<boolean>(readStoredValue)

  React.useEffect(() => {
    const onStorage = () => setEnabledState(readStoredValue())
    window.addEventListener("storage", onStorage)
    return () => window.removeEventListener("storage", onStorage)
  }, [])

  const setEnabled = React.useCallback((value: boolean) => {
    localStorage.setItem(STORAGE_KEY, String(value))
    setEnabledState(value)
    // The native "storage" event only fires in *other* tabs/windows;
    // dispatch it here too so every component using this hook in the
    // current tab re-reads the new value without prop drilling.
    window.dispatchEvent(new Event("storage"))
  }, [])

  return { enabled, setEnabled }
}
