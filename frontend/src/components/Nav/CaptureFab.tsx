import { Plus } from "lucide-react"
import { useState } from "react"

import { CaptureForm } from "@/components/Today/CaptureForm"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

/**
 * The phone floating "+" button above the bottom bar (docs/design/
 * ui-guidelines.md §2): opens the same capture box as the Today card, so
 * capture is reachable from any section, not just Today.
 */
function CaptureFab() {
  const [open, setOpen] = useState(false)

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Capture"
        className="fixed right-4 z-20 flex size-14 items-center justify-center rounded-full bg-rd-ink text-white shadow-lg"
        style={{
          bottom: "calc(6.25rem + env(safe-area-inset-bottom))",
        }}
      >
        <Plus className="size-6" aria-hidden="true" />
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="gap-3 p-4">
          <DialogHeader>
            <DialogTitle>Capture</DialogTitle>
            <DialogDescription>Write anything down.</DialogDescription>
          </DialogHeader>
          <CaptureForm />
        </DialogContent>
      </Dialog>
    </>
  )
}

export { CaptureFab }
