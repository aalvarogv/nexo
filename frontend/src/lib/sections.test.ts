import { describe, expect, test } from "bun:test"
import {
  isSection,
  sectionAccentClasses,
  sectionGradient,
  sectionTintClasses,
} from "./sections"

describe("sections", () => {
  test("isSection accepts the seven defined sections", () => {
    expect(isSection("today")).toBe(true)
    expect(isSection("environment")).toBe(true)
    expect(isSection("made-up")).toBe(false)
  })

  test("sectionTintClasses returns a literal, section-specific class string", () => {
    expect(sectionTintClasses("work")).toBe(
      "bg-rd-work-tint text-rd-work-strong",
    )
  })

  test("sectionAccentClasses returns a literal, section-specific class string", () => {
    expect(sectionAccentClasses("health")).toBe("bg-rd-health-accent")
  })

  test("sectionGradient layers a radial highlight over that section's diagonal gradient", () => {
    const result = sectionGradient("today")
    expect(result).toContain("radial-gradient(")
    expect(result).toContain("var(--rd-today-accent)")
    expect(result).toContain(
      "linear-gradient(135deg, var(--rd-today-gradient-from) 0%, var(--rd-today-gradient-to) 100%)",
    )
  })
})
