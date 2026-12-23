import { useId, useState } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  fieldsFromSchema,
  type PayloadErrors,
  type PayloadField,
  type PayloadValues,
  payloadFromValues,
  valuesFromPayload,
} from "@/lib/payloadSchema"
import { cn } from "@/lib/utils"

type Mode = "form" | "json"

type ApprovalPayloadEditorProps = {
  schema: Record<string, unknown>
  payload: Record<string, unknown> | null
  // Field errors returned by the server (422) for the last submission.
  serverErrors: PayloadErrors | null
  submitting: boolean
  onApprove: (editedPayload: Record<string, unknown>) => void
  onCancel: () => void
}

function FieldInput({
  field,
  value,
  error,
  onChange,
}: {
  field: PayloadField
  value: string | boolean
  error: string | undefined
  onChange: (value: string | boolean) => void
}) {
  const id = useId()
  const errorId = `${id}-error`
  const describedBy = error ? errorId : undefined

  let control: React.ReactNode
  if (field.kind === "boolean") {
    control = (
      <div className="flex items-center gap-2">
        <Checkbox
          id={id}
          checked={value === true}
          onCheckedChange={(checked) => onChange(checked === true)}
          aria-describedby={describedBy}
        />
        <Label htmlFor={id}>{field.title}</Label>
      </div>
    )
  } else if (field.options) {
    control = (
      <Select value={String(value)} onValueChange={onChange}>
        <SelectTrigger
          id={id}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          className="w-full"
        >
          <SelectValue placeholder="Choose…" />
        </SelectTrigger>
        <SelectContent>
          {field.options.map((option) => (
            <SelectItem key={option} value={option}>
              {option}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    )
  } else {
    const numeric = field.kind === "integer" || field.kind === "number"
    control = (
      <Input
        id={id}
        type={numeric ? "number" : "text"}
        inputMode={numeric ? "decimal" : undefined}
        step={field.kind === "integer" ? 1 : undefined}
        min={field.minimum}
        max={field.maximum}
        value={String(value)}
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        onChange={(event) => onChange(event.target.value)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-1.5">
      {field.kind !== "boolean" && (
        <Label htmlFor={id}>
          {field.title}
          {field.required && <span className="text-muted-foreground">*</span>}
        </Label>
      )}
      {control}
      {error && (
        <p id={errorId} className="text-xs text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}

/**
 * Edits a pending approval's payload before approving it: a form generated
 * from the action type's payload schema by default, raw JSON as an
 * "advanced" fallback (and the only mode when the schema has field kinds
 * the form can't render). Either way the backend validates the edit
 * against the same schema before anything executes.
 */
export function ApprovalPayloadEditor({
  schema,
  payload,
  serverErrors,
  submitting,
  onApprove,
  onCancel,
}: ApprovalPayloadEditorProps) {
  const fields = fieldsFromSchema(schema)
  const [mode, setMode] = useState<Mode>(fields ? "form" : "json")
  const [values, setValues] = useState<PayloadValues>(() =>
    fields ? valuesFromPayload(fields, payload) : {},
  )
  const [json, setJson] = useState(() => JSON.stringify(payload ?? {}, null, 2))
  const [localErrors, setLocalErrors] = useState<PayloadErrors>({})
  const [jsonError, setJsonError] = useState<string | null>(null)
  const jsonId = useId()

  const errors = { ...serverErrors, ...localErrors }

  function parseJson(): Record<string, unknown> | null {
    try {
      const parsed: unknown = JSON.parse(json)
      if (
        typeof parsed !== "object" ||
        parsed === null ||
        Array.isArray(parsed)
      ) {
        setJsonError("Must be a JSON object")
        return null
      }
      setJsonError(null)
      return parsed as Record<string, unknown>
    } catch {
      setJsonError("Not valid JSON")
      return null
    }
  }

  function switchMode(next: Mode) {
    if (!fields) return
    if (next === "json") {
      const built = payloadFromValues(fields, values)
      setJson(
        JSON.stringify(built.ok ? built.payload : (payload ?? {}), null, 2),
      )
      setJsonError(null)
    } else {
      const parsed = parseJson()
      if (parsed === null) return
      setValues(valuesFromPayload(fields, parsed))
      setLocalErrors({})
    }
    setMode(next)
  }

  function submit(event: React.FormEvent) {
    event.preventDefault()
    if (mode === "json" || !fields) {
      const parsed = parseJson()
      if (parsed !== null) onApprove(parsed)
      return
    }
    const built = payloadFromValues(fields, values)
    if (!built.ok) {
      setLocalErrors(built.errors)
      return
    }
    setLocalErrors({})
    onApprove(built.payload)
  }

  const serverErrorsWithoutField =
    mode === "json" && serverErrors
      ? Object.entries(serverErrors).map(([name, msg]) => `${name}: ${msg}`)
      : []

  return (
    // noValidate: the browser's own constraint popups (from min/max) would
    // block submit before our inline, field-level messages could show.
    <form
      noValidate
      onSubmit={submit}
      aria-label="Edit payload"
      className="flex flex-col gap-3 rounded-md bg-muted/40 p-3"
    >
      {mode === "form" && fields ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map((field) => (
            <FieldInput
              key={field.name}
              field={field}
              value={values[field.name] ?? ""}
              error={errors[field.name]}
              onChange={(value) => {
                setValues((current) => ({ ...current, [field.name]: value }))
                setLocalErrors(({ [field.name]: _cleared, ...rest }) => rest)
              }}
            />
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={jsonId}>Payload (JSON)</Label>
          <textarea
            id={jsonId}
            value={json}
            onChange={(event) => setJson(event.target.value)}
            rows={6}
            spellCheck={false}
            aria-invalid={Boolean(jsonError)}
            className={cn(
              "w-full rounded-md border bg-background px-3 py-2 font-mono text-xs shadow-xs outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
              jsonError && "border-destructive",
            )}
          />
          {jsonError && <p className="text-xs text-destructive">{jsonError}</p>}
          {serverErrorsWithoutField.map((message) => (
            <p key={message} className="text-xs text-destructive">
              {message}
            </p>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <LoadingButton type="submit" size="sm" loading={submitting}>
            Approve with changes
          </LoadingButton>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={onCancel}
            disabled={submitting}
          >
            Cancel
          </Button>
        </div>
        {fields && (
          <Button
            type="button"
            size="sm"
            variant="link"
            className="px-0 text-muted-foreground"
            onClick={() => switchMode(mode === "form" ? "json" : "form")}
          >
            {mode === "form" ? "Advanced: edit raw JSON" : "Back to form"}
          </Button>
        )}
      </div>
    </form>
  )
}
