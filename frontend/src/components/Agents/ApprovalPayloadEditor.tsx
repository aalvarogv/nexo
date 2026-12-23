import { useEffect, useId, useState } from "react"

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
  type ServerErrors,
  valuesFromPayload,
} from "@/lib/payloadSchema"
import { pluralize } from "@/lib/plural"
import { cn } from "@/lib/utils"

type Mode = "form" | "json"

type ApprovalPayloadEditorProps = {
  schema: Record<string, unknown>
  payload: Record<string, unknown> | null
  // Errors the server returned (422) for the last submission.
  serverErrors: ServerErrors | null
  // Increments on each new server rejection (422).
  serverRejection: number
  // Called when the owner changes something, so the parent can drop
  // server errors that no longer apply: a field name, or null for "all".
  onEdited: (fieldName: string | null) => void
  submitting: boolean
  onApprove: (editedPayload: Record<string, unknown>) => void
  onCancel: () => void
}

// iOS's numeric keypads have no minus key, so a field that may go
// negative gets the full keyboard (with a pattern hinting the format).
function numericInputProps(field: PayloadField): {
  inputMode: "numeric" | "decimal" | "text"
  pattern: string
} {
  const integer = field.kind === "integer"
  if (field.minimum !== undefined && field.minimum >= 0) {
    return integer
      ? { inputMode: "numeric", pattern: "[0-9]*" }
      : { inputMode: "decimal", pattern: "[0-9]*[.]?[0-9]*" }
  }
  return {
    inputMode: "text",
    pattern: integer ? "-?[0-9]*" : "-?[0-9]*[.]?[0-9]*",
  }
}

function FieldInput({
  id,
  field,
  value,
  error,
  onChange,
}: {
  id: string
  field: PayloadField
  value: string | boolean
  error: string | undefined
  onChange: (value: string | boolean) => void
}) {
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy =
    [error ? errorId : null, field.readOnly ? hintId : null]
      .filter(Boolean)
      .join(" ") || undefined
  const common = {
    id,
    disabled: field.readOnly,
    "aria-invalid": Boolean(error),
    "aria-describedby": describedBy,
    "aria-required": field.required || undefined,
  }

  let control: React.ReactNode
  if (field.kind === "boolean") {
    control = (
      <div className="flex min-h-11 items-center gap-2">
        <Checkbox
          {...common}
          checked={value === true}
          onCheckedChange={(checked) => onChange(checked === true)}
        />
        <Label htmlFor={id}>{field.title}</Label>
      </div>
    )
  } else if (field.options) {
    control = (
      <Select
        value={String(value)}
        onValueChange={onChange}
        disabled={field.readOnly}
      >
        <SelectTrigger {...common} className="w-full">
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
        {...common}
        type="text"
        {...(numeric ? numericInputProps(field) : {})}
        value={String(value)}
        onChange={(event) => onChange(event.target.value)}
      />
    )
  }

  return (
    <div className="flex flex-col gap-1.5">
      {field.kind !== "boolean" && (
        <Label htmlFor={id}>
          {field.title}
          {field.required && !field.readOnly && (
            <span aria-hidden="true" className="text-muted-foreground">
              *
            </span>
          )}
        </Label>
      )}
      {control}
      {field.readOnly && (
        <p id={hintId} className="text-xs text-muted-foreground">
          Can't be changed
        </p>
      )}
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
 * against the same schema — read-only fields included — before anything
 * executes.
 */
export function ApprovalPayloadEditor({
  schema,
  payload,
  serverErrors,
  serverRejection,
  onEdited,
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
  const baseId = useId()
  const [attempt, setAttempt] = useState(0)
  const fieldId = (name: string) => `${baseId}-${name}`
  const jsonId = `${baseId}-json`
  const jsonErrorId = `${baseId}-json-error`

  // Move focus into the editor when it opens (the Edit button it replaced
  // is gone), and to the first control after switching modes: the first
  // editable field by id (a querySelector could land on a Radix control's
  // hidden input), or the JSON textarea.
  // biome-ignore lint/correctness/useExhaustiveDependencies: re-run on mode change only
  useEffect(() => {
    const first =
      mode === "form" ? fields?.find((field) => !field.readOnly) : undefined
    document.getElementById(first ? fieldId(first.name) : jsonId)?.focus()
  }, [mode])

  // A server-side rejection (422) moves focus like a client-side one does.
  // Keyed on the rejection count, not the errors object, which changes on
  // every edit as errors clear — keying on it would yank focus mid-typing.
  // biome-ignore lint/correctness/useExhaustiveDependencies: only on a new rejection
  useEffect(() => {
    if (serverRejection === 0 || !serverErrors) return
    const first =
      mode === "form"
        ? fields?.find((field) => field.name in serverErrors.fields)
        : undefined
    document.getElementById(first ? fieldId(first.name) : jsonId)?.focus()
  }, [serverRejection])

  const fieldErrors: PayloadErrors = {
    ...(serverErrors?.fields ?? {}),
    ...localErrors,
  }
  const generalErrors = [
    ...new Set([
      ...(serverErrors?.general ?? []),
      // In JSON mode there are no fields to attach messages to.
      ...(mode === "json"
        ? Object.entries(serverErrors?.fields ?? {}).map(
            ([name, msg]) => `${name}: ${msg}`,
          )
        : []),
    ]),
  ]
  const invalidFieldCount =
    mode === "form" ? Object.keys(fieldErrors).length : 0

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
      const built = payloadFromValues(fields, values, payload)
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
    setAttempt((n) => n + 1)
    if (mode === "json" || !fields) {
      const parsed = parseJson()
      if (parsed === null) {
        document.getElementById(jsonId)?.focus()
        return
      }
      onApprove(parsed)
      return
    }
    const built = payloadFromValues(fields, values, payload)
    if (!built.ok) {
      setLocalErrors(built.errors)
      const firstInvalid = fields.find((f) => f.name in built.errors)
      if (firstInvalid)
        document.getElementById(fieldId(firstInvalid.name))?.focus()
      return
    }
    setLocalErrors({})
    onApprove(built.payload)
  }

  return (
    // noValidate: the browser's own constraint popups (e.g. from a
    // pattern) would block submit before our inline messages could show.
    <form
      noValidate
      onSubmit={submit}
      aria-label="Edit payload"
      className="flex flex-col gap-3 rounded-md bg-muted/40 p-3"
    >
      {(invalidFieldCount > 0 || generalErrors.length > 0) && (
        <div
          // Remounted per attempt, so a repeat failure is announced again.
          key={attempt}
          role="alert"
          className="flex flex-col gap-1 rounded-md border border-destructive/40 p-2 text-xs text-destructive"
        >
          {invalidFieldCount > 0 && (
            <p>Fix {pluralize(invalidFieldCount, "field")} below.</p>
          )}
          {generalErrors.map((message) => (
            <p key={message}>{message}</p>
          ))}
        </div>
      )}

      {mode === "form" && fields ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map((field) => (
            <FieldInput
              key={field.name}
              id={fieldId(field.name)}
              field={field}
              value={values[field.name] ?? ""}
              error={fieldErrors[field.name]}
              onChange={(value) => {
                setValues((current) => ({ ...current, [field.name]: value }))
                setLocalErrors(({ [field.name]: _cleared, ...rest }) => rest)
                onEdited(field.name)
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
            onChange={(event) => {
              setJson(event.target.value)
              onEdited(null)
            }}
            rows={6}
            spellCheck={false}
            aria-invalid={Boolean(jsonError)}
            aria-describedby={jsonError ? jsonErrorId : undefined}
            className={cn(
              "w-full rounded-md border bg-background px-3 py-2 font-mono text-xs shadow-xs outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
              jsonError && "border-destructive",
            )}
          />
          {jsonError && (
            <p id={jsonErrorId} className="text-xs text-destructive">
              {jsonError}
            </p>
          )}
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
