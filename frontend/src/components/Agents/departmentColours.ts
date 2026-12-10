// Maps a `Department.colour` value (see docs/design/ui-guidelines.md
// "Department colours") to the domain-token class bundle it reuses, in the
// same shape as MetricCard's "Intensity by theme" styling.
const colourClasses = {
  violet: {
    border: "border-domain-mail",
    wash: "bg-domain-mail/8",
    icon: "bg-domain-mail/20 text-domain-mail",
    text: "text-domain-mail",
    fill: "dark:bg-domain-mail-fill",
  },
  blue: {
    border: "border-domain-agenda",
    wash: "bg-domain-agenda/8",
    icon: "bg-domain-agenda/20 text-domain-agenda",
    text: "text-domain-agenda",
    fill: "dark:bg-domain-agenda-fill",
  },
  amber: {
    border: "border-domain-tasks",
    wash: "bg-domain-tasks/8",
    icon: "bg-domain-tasks/20 text-domain-tasks",
    text: "text-domain-tasks",
    fill: "dark:bg-domain-tasks-fill",
  },
  slate: {
    border: "border-domain-weather",
    wash: "bg-domain-weather/8",
    icon: "bg-domain-weather/20 text-domain-weather",
    text: "text-domain-weather",
    fill: "dark:bg-domain-weather-fill",
  },
  teal: {
    border: "border-domain-money",
    wash: "bg-domain-money/8",
    icon: "bg-domain-money/20 text-domain-money",
    text: "text-domain-money",
    fill: "dark:bg-domain-money-fill",
  },
  green: {
    border: "border-domain-habits",
    wash: "bg-domain-habits/8",
    icon: "bg-domain-habits/20 text-domain-habits",
    text: "text-domain-habits",
    fill: "dark:bg-domain-habits-fill",
  },
  orange: {
    border: "border-domain-business",
    wash: "bg-domain-business/8",
    icon: "bg-domain-business/20 text-domain-business",
    text: "text-domain-business",
    fill: "dark:bg-domain-business-fill",
  },
  grey: {
    border: "border-domain-system",
    wash: "bg-domain-system/8",
    icon: "bg-domain-system/20 text-domain-system",
    text: "text-domain-system",
    fill: "dark:bg-domain-system-fill",
  },
} as const

const fallback = colourClasses.grey

export function departmentClasses(colour: string) {
  return colourClasses[colour as keyof typeof colourClasses] ?? fallback
}
