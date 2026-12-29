import { Star } from "lucide-react"

import { MAIL_CATEGORIES } from "@/lib/mailCategory"
import { cn } from "@/lib/utils"

// "vip" is a sentinel, not a real `MailMessage.category` — selecting it
// fetches every category and filters to VIP senders client-side
// (lib/mailCategory.isVipSender), since VIP cuts across categories.
export type MailFilter = "vip" | (typeof MAIL_CATEGORIES)[number]

interface MailFilterChipsProps {
  selected: MailFilter | null
  onSelect: (filter: MailFilter | null) => void
  total: number
  byCategory: Record<string, number>
  vipCount: number
}

/** The title row's filter chips (issue #61, replacing the old "By
 * category" card): All, VIP and every category that has mail, each with
 * its own count. */
export function MailFilterChips({
  selected,
  onSelect,
  total,
  byCategory,
  vipCount,
}: MailFilterChipsProps) {
  return (
    <fieldset className="-m-1 flex min-w-0 shrink-0 gap-2 overflow-x-auto border-0 p-1">
      <legend className="sr-only">Filter mail</legend>
      <button
        type="button"
        aria-pressed={selected === null}
        onClick={() => onSelect(null)}
        className={cn(
          "min-h-9 shrink-0 rounded-full px-3.5 text-[13px] font-medium",
          selected === null
            ? "bg-rd-ink text-white"
            : "bg-rd-divider text-rd-ink",
        )}
      >
        All · {total}
      </button>
      {vipCount > 0 && (
        <button
          type="button"
          aria-pressed={selected === "vip"}
          onClick={() => onSelect(selected === "vip" ? null : "vip")}
          className={cn(
            "min-h-9 shrink-0 rounded-full px-3.5 text-[13px] font-medium",
            selected === "vip"
              ? "bg-rd-ink text-white"
              : "bg-rd-divider text-rd-ink",
          )}
        >
          <Star aria-hidden="true" className="inline size-3.5 fill-current" />{" "}
          VIP · {vipCount}
        </button>
      )}
      {MAIL_CATEGORIES.filter((category) => byCategory[category] > 0).map(
        (category) => (
          <button
            key={category}
            type="button"
            aria-pressed={selected === category}
            onClick={() => onSelect(selected === category ? null : category)}
            className={cn(
              "min-h-9 shrink-0 rounded-full px-3.5 text-[13px] font-medium capitalize",
              selected === category
                ? "bg-rd-ink text-white"
                : "bg-rd-divider text-rd-ink",
            )}
          >
            {category} · {byCategory[category]}
          </button>
        ),
      )}
    </fieldset>
  )
}
