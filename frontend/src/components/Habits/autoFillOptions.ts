// Mirrors the backend's HABIT_AUTO_FILL_SOURCES validation (app/models.py):
// "workout" only fills boolean habits, "steps"/"sleep_hours" only numeric
// ones. See docs/agents/baymax.md "Actions and autonomy".
export const NONE_AUTO_FILL = "none"

export const AUTO_FILL_OPTIONS = {
  boolean: [{ value: "workout", label: "Workout logged (Baymax)" }],
  numeric: [
    { value: "steps", label: "Steps (Baymax)" },
    { value: "sleep_hours", label: "Sleep hours (Baymax)" },
  ],
} as const
