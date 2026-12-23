import { describe, expect, test } from "bun:test"

import {
  errorsFromServer,
  fieldsFromSchema,
  type PayloadField,
  payloadFromValues,
  samePayload,
  valuesFromPayload,
} from "../src/lib/payloadSchema"

// Shaped like what Pydantic's model_json_schema() emits for a flat model.
const SCHEMA = {
  type: "object",
  required: ["reference", "message", "priority"],
  properties: {
    reference: { type: "string", title: "Reference", readOnly: true },
    message: { type: "string", title: "Message", minLength: 1, maxLength: 20 },
    priority: { type: "integer", title: "Priority", minimum: 1, maximum: 5 },
    ratio: { type: "number", title: "Ratio" },
    channel: { type: "string", title: "Channel", enum: ["in_app", "telegram"] },
    notify: { type: "boolean", title: "Notify" },
    note: { type: "string", title: "Note" },
  },
}

function fields(): PayloadField[] {
  const parsed = fieldsFromSchema(SCHEMA)
  if (parsed === null) throw new Error("schema should be supported")
  return parsed
}

const ORIGINAL = {
  reference: "REF-1",
  message: "Water the plants",
  priority: 2,
  channel: "in_app",
}

function build(overrides: Record<string, string | boolean>) {
  const values = { ...valuesFromPayload(fields(), ORIGINAL), ...overrides }
  return payloadFromValues(fields(), values, ORIGINAL)
}

describe("fieldsFromSchema", () => {
  test("turns a flat schema into fields", () => {
    const byName = Object.fromEntries(fields().map((f) => [f.name, f]))
    expect(byName.reference).toMatchObject({
      kind: "string",
      required: true,
      readOnly: true,
    })
    expect(byName.priority).toMatchObject({
      kind: "integer",
      minimum: 1,
      maximum: 5,
    })
    expect(byName.channel.options).toEqual(["in_app", "telegram"])
    expect(byName.notify).toMatchObject({ kind: "boolean", required: false })
    expect(byName.note.title).toBe("Note")
  })

  test("falls back to the property name when there is no title", () => {
    const parsed = fieldsFromSchema({ properties: { x: { type: "string" } } })
    expect(parsed?.[0].title).toBe("x")
  })

  test.each([
    ["a nested object", { type: "object", properties: {} }],
    ["an array", { type: "array", items: { type: "string" } }],
    ["a $ref", { $ref: "#/$defs/Other" }],
    ["a union without a type", { anyOf: [{ type: "string" }] }],
  ])("returns null for %s, so the editor uses raw JSON", (_label, prop) => {
    expect(fieldsFromSchema({ properties: { x: prop } })).toBeNull()
  })

  test("returns null for something that isn't a schema", () => {
    expect(fieldsFromSchema(null)).toBeNull()
    expect(fieldsFromSchema({ type: "object" })).toBeNull()
  })
})

describe("payloadFromValues", () => {
  test("an untouched form reproduces the original exactly", () => {
    const built = build({})
    expect(built).toEqual({ ok: true, payload: ORIGINAL })
  })

  test("an absent optional boolean stays absent unless checked", () => {
    expect(build({})).toEqual({ ok: true, payload: ORIGINAL })
    expect(build({ notify: true })).toEqual({
      ok: true,
      payload: { ...ORIGINAL, notify: true },
    })
  })

  test("an optional field that was null stays null when left empty", () => {
    const original = { ...ORIGINAL, note: null }
    const values = valuesFromPayload(fields(), original)
    expect(payloadFromValues(fields(), values, original)).toEqual({
      ok: true,
      payload: original,
    })
  })

  test("clearing an optional field that had a value removes it", () => {
    const original = { ...ORIGINAL, note: "remember" }
    const values = { ...valuesFromPayload(fields(), original), note: "" }
    expect(payloadFromValues(fields(), values, original)).toEqual({
      ok: true,
      payload: ORIGINAL,
    })
  })

  test("whitespace-only differences keep the original string", () => {
    expect(build({ message: "  Water the plants  " })).toEqual({
      ok: true,
      payload: ORIGINAL,
    })
  })

  test("a read-only field keeps its original value whatever is typed", () => {
    expect(build({ reference: "REF-999" })).toEqual({
      ok: true,
      payload: ORIGINAL,
    })
  })

  test("numbers are parsed, integers must be whole", () => {
    expect(build({ priority: "4", ratio: "0.5" })).toEqual({
      ok: true,
      payload: { ...ORIGINAL, priority: 4, ratio: 0.5 },
    })
    expect(build({ priority: "2.5" })).toEqual({
      ok: false,
      errors: { priority: "Must be a whole number" },
    })
    expect(build({ ratio: "abc" })).toEqual({
      ok: false,
      errors: { ratio: "Must be a number" },
    })
  })

  test("negative numbers parse (no minimum on ratio)", () => {
    expect(build({ ratio: "-1.5" })).toEqual({
      ok: true,
      payload: { ...ORIGINAL, ratio: -1.5 },
    })
  })

  test.each([
    [{ priority: "0" }, { priority: "Must be at least 1" }],
    [{ priority: "6" }, { priority: "Must be at most 5" }],
    [{ message: "" }, { message: "Required" }],
    [{ message: "x".repeat(21) }, { message: "At most 20 characters" }],
    [{ channel: "email" }, { channel: "Pick one of the options" }],
  ])("refuses %o", (overrides, errors) => {
    expect(build(overrides)).toEqual({ ok: false, errors })
  })

  test("reports every invalid field at once", () => {
    const built = build({ priority: "9", message: "" })
    expect(built.ok).toBe(false)
    if (!built.ok)
      expect(Object.keys(built.errors).sort()).toEqual(["message", "priority"])
  })
})

describe("samePayload", () => {
  test("ignores key order, including nested", () => {
    expect(
      samePayload({ a: 1, b: { c: [1, 2] } }, { b: { c: [1, 2] }, a: 1 }),
    ).toBe(true)
  })

  test("sees differences in values, extra keys and array order", () => {
    expect(samePayload({ a: 1 }, { a: 2 })).toBe(false)
    expect(samePayload({ a: 1 }, { a: 1, b: 2 })).toBe(false)
    expect(samePayload([1, 2], [2, 1])).toBe(false)
    expect(samePayload({ a: null }, {})).toBe(false)
  })
})

describe("errorsFromServer", () => {
  const names = ["message", "priority"]

  test("maps FastAPI body errors to fields, stripping the loc prefix", () => {
    const detail = [
      {
        loc: ["body", "edited_payload", "priority"],
        msg: "too big",
        type: "x",
      },
      {
        loc: ["message"],
        msg: "This field can't be changed",
        type: "read_only",
      },
    ]
    expect(errorsFromServer(detail, names)).toEqual({
      fields: { priority: "too big", message: "This field can't be changed" },
      general: [],
    })
  })

  test("keeps errors it can't map as general messages", () => {
    const detail = [
      { loc: ["body", "decision"], msg: "bad value", type: "x" },
      { loc: [], msg: "something else", type: "x" },
    ]
    expect(errorsFromServer(detail, names)).toEqual({
      fields: {},
      general: ["decision: bad value", "something else"],
    })
  })

  test("a string detail becomes a general message", () => {
    expect(errorsFromServer("expired", names)).toEqual({
      fields: {},
      general: ["expired"],
    })
  })

  test("returns null for junk", () => {
    expect(errorsFromServer(undefined, names)).toBeNull()
    expect(errorsFromServer({ nope: true }, names)).toBeNull()
    expect(errorsFromServer([{ msg: 3 }, "x"], names)).toBeNull()
  })
})
