import { Briefcase, GraduationCap, HeartPulse, User } from "lucide-react"

// Task.life_area is a plain optional `str` column (TASK_LIFE_AREAS in
// app/models.py) — narrow it back to the four real values here.
export type LifeArea = "work" | "study" | "health" | "personal"

export const LIFE_AREAS: readonly LifeArea[] = [
  "work",
  "study",
  "health",
  "personal",
]

const LABELS: Record<LifeArea, string> = {
  work: "Work",
  study: "Study",
  health: "Health",
  personal: "Personal",
}

const ICONS: Record<LifeArea, typeof Briefcase> = {
  work: Briefcase,
  study: GraduationCap,
  health: HeartPulse,
  personal: User,
}

// docs/design/ui-guidelines.md §3: "Task and item tags use the colour of
// the life area they belong to … Personal uses the neutral chip." Work and
// Health reuse those sections' own tint/strong tokens. Study has no
// corresponding top-level section (only Work, Health and Personal are
// defined there), so it gets the same neutral treatment as Personal,
// distinguished by its own icon and label rather than an unreviewed colour.
const CHIP_CLASSES: Record<LifeArea, string> = {
  work: "bg-rd-work-tint text-rd-work-strong",
  health: "bg-rd-health-tint text-rd-health-strong",
  study: "bg-rd-divider text-rd-ink-2",
  personal: "bg-rd-divider text-rd-ink-2",
}

export function isLifeArea(
  value: string | null | undefined,
): value is LifeArea {
  return (
    value === "work" ||
    value === "study" ||
    value === "health" ||
    value === "personal"
  )
}

export function lifeAreaLabel(area: LifeArea): string {
  return LABELS[area]
}

export function lifeAreaIcon(area: LifeArea): typeof Briefcase {
  return ICONS[area]
}

export function lifeAreaChipClasses(area: LifeArea): string {
  return CHIP_CLASSES[area]
}
