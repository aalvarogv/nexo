import { useId, useState } from "react"

/**
 * Capture has no parsing endpoint yet — the box is real, but "Sort into
 * Plan" stays disabled with an honest caption rather than faking a result.
 * Shared by the inline Today card and the mobile capture dialog so both
 * stay in sync.
 */
export function CaptureForm() {
  const [value, setValue] = useState("")
  const textareaId = useId()

  return (
    <div className="flex flex-col gap-3">
      <label htmlFor={textareaId} className="text-[13px] text-rd-muted">
        Write anything. Sorting it into tasks, events and habits isn't built yet
        — add those from their own screens for now.
      </label>
      <textarea
        id={textareaId}
        rows={3}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="dentist Tue 16:00"
        className="resize-none rounded-2xl bg-rd-surface-subtle p-3.5 font-sans text-sm leading-[1.6] text-rd-ink outline-none"
      />
      <button
        type="button"
        disabled
        className="h-11 self-end rounded-full bg-rd-ink px-5 text-sm font-semibold text-white disabled:opacity-40"
      >
        Sort into plan
      </button>
    </div>
  )
}
