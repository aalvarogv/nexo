/** The redesign's 8 section identities (docs/design/ui-guidelines.md §3). */
export type Section =
  | "today"
  | "plan"
  | "inbox"
  | "work"
  | "health"
  | "training"
  | "agents"
  | "environment"

const SECTIONS: readonly Section[] = [
  "today",
  "plan",
  "inbox",
  "work",
  "health",
  "training",
  "agents",
  "environment",
]

export function isSection(value: string): value is Section {
  return (SECTIONS as readonly string[]).includes(value)
}

// Tailwind's build-time scanner only picks up literal class strings, so each
// section's classes are spelled out in full here rather than built with
// `` `bg-rd-${section}-tint` `` template interpolation, which it can't see.
const TINT_CLASSES: Record<Section, string> = {
  today: "bg-rd-today-tint text-rd-today-strong",
  plan: "bg-rd-plan-tint text-rd-plan-strong",
  inbox: "bg-rd-inbox-tint text-rd-inbox-strong",
  work: "bg-rd-work-tint text-rd-work-strong",
  health: "bg-rd-health-tint text-rd-health-strong",
  training: "bg-rd-training-tint text-rd-training-strong",
  agents: "bg-rd-agents-tint text-rd-agents-strong",
  environment: "bg-rd-environment-tint text-rd-environment-strong",
}

const ACCENT_CLASSES: Record<Section, string> = {
  today: "bg-rd-today-accent",
  plan: "bg-rd-plan-accent",
  inbox: "bg-rd-inbox-accent",
  work: "bg-rd-work-accent",
  health: "bg-rd-health-accent",
  training: "bg-rd-training-accent",
  agents: "bg-rd-agents-accent",
  environment: "bg-rd-environment-accent",
}

/** Tailwind classes for a tinted chip/badge background and its matching text. */
export function sectionTintClasses(section: Section): string {
  return TINT_CLASSES[section]
}

/** Tailwind classes for a solid accent background (e.g. a dot or a button). */
export function sectionAccentClasses(section: Section): string {
  return ACCENT_CLASSES[section]
}

/** `environment` has no hero-card gradient defined in the guidelines. */
export type GradientSection = Exclude<Section, "environment">

/**
 * A hero card's full background (§3): a soft radial highlight — about 50%
 * opacity of the section's accent colour, top right, fading to transparent —
 * layered over the section's diagonal gradient.
 */
export function sectionGradient(section: GradientSection): string {
  const highlight = `radial-gradient(60% 55% at 80% 20%, color-mix(in srgb, var(--rd-${section}-accent) 50%, transparent) 0%, transparent 70%)`
  const base = `linear-gradient(135deg, var(--rd-${section}-gradient-from) 0%, var(--rd-${section}-gradient-to) 100%)`
  return `${highlight}, ${base}`
}
