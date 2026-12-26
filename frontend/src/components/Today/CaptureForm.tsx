import { useId } from "react"

import { useQuickAddTask } from "@/hooks/useQuickAddTask"

/**
 * Capture sorts into tasks only so far — events and habits still aren't
 * wired up. Shares its parser and submit logic with Plan's quick-add box
 * via useQuickAddTask. Shared by the inline Today card and the mobile
 * capture dialog so both stay in sync.
 */
export function CaptureForm() {
  const { value, setValue, parsed, preview, submit, isPending } =
    useQuickAddTask()
  const textareaId = useId()

  return (
    <div className="flex flex-col gap-3">
      <label htmlFor={textareaId} className="text-[13px] text-rd-muted">
        Write a task. Sorting into events and habits isn't built yet — add those
        from their own screens for now.
      </label>
      <textarea
        id={textareaId}
        rows={3}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="dentist Tue 16:00"
        className="resize-none rounded-2xl bg-rd-surface-subtle p-3.5 font-sans text-sm leading-[1.6] text-rd-ink outline-none"
      />
      {parsed &&
        (parsed.title ||
          parsed.dueDate ||
          parsed.dueTime ||
          parsed.recurrence) && (
          <p className="text-[13px] text-rd-muted px-0.5">
            {parsed.title ? `${parsed.title} · ` : ""}
            {preview}
          </p>
        )}
      <button
        type="button"
        onClick={submit}
        disabled={!value.trim() || isPending}
        className="h-11 self-end rounded-full bg-rd-ink px-5 text-sm font-semibold text-white disabled:opacity-40"
      >
        Sort into plan
      </button>
    </div>
  )
}
