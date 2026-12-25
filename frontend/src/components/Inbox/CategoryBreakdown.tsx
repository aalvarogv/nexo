import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { MAIL_CATEGORIES } from "@/lib/mailCategory"
import { cn } from "@/lib/utils"

interface CategoryBreakdownProps {
  byCategory: Record<string, number>
  selected: string | null
  onSelect: (category: string | null) => void
  isPending: boolean
  isError: boolean
  onRetry: () => void
}

export function CategoryBreakdown({
  byCategory,
  selected,
  onSelect,
  isPending,
  isError,
  onRetry,
}: CategoryBreakdownProps) {
  const present = MAIL_CATEGORIES.filter((category) => byCategory[category] > 0)

  return (
    <SurfaceCard className="lg:w-[320px] lg:flex-none">
      <SurfaceCardHeader title="By category" />
      {isPending ? (
        <div className="flex flex-col gap-2.5">
          {Array.from({ length: 3 }, (_, i) => (
            <div
              key={i}
              className="h-9 animate-pulse rounded-lg bg-rd-divider"
            />
          ))}
        </div>
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm text-rd-muted">
          <span>Couldn't load.</span>
          <button
            type="button"
            onClick={onRetry}
            className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      ) : present.length === 0 ? (
        <p className="text-sm text-rd-muted">No mail stored yet.</p>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {present.map((category) => (
            <li key={category}>
              <button
                type="button"
                aria-pressed={selected === category}
                onClick={() =>
                  onSelect(selected === category ? null : category)
                }
                className={cn(
                  "flex min-h-11 w-full items-center gap-2.5 rounded-lg px-2 text-sm capitalize text-rd-ink",
                  selected === category && "bg-rd-divider font-semibold",
                )}
              >
                <span
                  className="size-2.5 shrink-0 rounded-full"
                  style={{
                    background: `var(--rd-${categorySection(category)}-accent)`,
                  }}
                />
                <span className="flex-1 text-left">{category}</span>
                <span className="font-semibold">{byCategory[category]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </SurfaceCard>
  )
}

// Each mail category is tinted with the section it most relates to
// (jobs -> work, scheduling -> plan, travel -> environment, important ->
// agents, matching the colours the reference design itself already
// chose) rather than inventing a second, unrelated colour palette.
function categorySection(category: string): string {
  switch (category) {
    case "jobs":
      return "work"
    case "scheduling":
      return "plan"
    case "travel":
      return "environment"
    case "important":
      return "agents"
    default:
      return "inbox"
  }
}
