import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"

interface ConfirmControlButtonProps {
  label: string
  title: string
  description: string
  confirmLabel: string
  variant?: "default" | "outline" | "destructive"
  loading: boolean
  disabled?: boolean
  onConfirm: () => void
}

/**
 * Every agent control (Run now, Pause/Resume, switch mode) asks for
 * confirmation before it takes effect — docs/design/ui-review-decisions.md,
 * Agents section. Shares the same confirm-dialog shape as
 * `Tasks/DeleteTask.tsx` rather than a new component kind.
 */
function ConfirmControlButton({
  label,
  title,
  description,
  confirmLabel,
  variant = "outline",
  loading,
  disabled,
  onConfirm,
}: ConfirmControlButtonProps) {
  const [isOpen, setIsOpen] = useState(false)
  const wasLoading = useRef(false)

  // Closes itself once the mutation this dialog triggered settles,
  // instead of closing immediately on click (which would hide the
  // confirm button's own loading state while the request is in flight).
  useEffect(() => {
    if (wasLoading.current && !loading) setIsOpen(false)
    wasLoading.current = loading
  }, [loading])

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!loading) setIsOpen(open)
      }}
    >
      <Button
        type="button"
        size="sm"
        variant={variant}
        disabled={disabled}
        onClick={() => setIsOpen(true)}
      >
        {label}
      </Button>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <DialogFooter className="mt-4">
          <DialogClose asChild>
            <Button variant="outline" disabled={loading}>
              Cancel
            </Button>
          </DialogClose>
          <LoadingButton
            variant={variant === "outline" ? "default" : variant}
            loading={loading}
            onClick={onConfirm}
          >
            {confirmLabel}
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export { ConfirmControlButton }
