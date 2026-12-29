import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import type { AgentPublic } from "@/client"
import { AgentsService } from "@/client"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const ALERT_CATEGORIES = [
  { key: "vip", label: "VIP" },
  { key: "important", label: "Important" },
  { key: "jobs", label: "Jobs" },
  { key: "scheduling", label: "Scheduling" },
  { key: "admin", label: "Admin" },
  { key: "promotions", label: "Promotions (weekly digest only)" },
] as const

type AlertCategoryKey = (typeof ALERT_CATEGORIES)[number]["key"]

const DEFAULT_CATEGORIES: Record<AlertCategoryKey, boolean> = {
  vip: true,
  important: true,
  jobs: true,
  scheduling: true,
  admin: false,
  promotions: false,
}

const DEFAULT_QUIET_HOURS = { start: "23:00", end: "08:00" }

interface TelegramAlertsConfig {
  categories: Record<AlertCategoryKey, boolean>
  quiet_hours: { start: string; end: string }
}

function readConfig(agent: AgentPublic): TelegramAlertsConfig {
  const raw = agent.config.telegram_alerts
  const stored =
    raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {}
  const storedCategories =
    stored.categories && typeof stored.categories === "object"
      ? (stored.categories as Record<string, unknown>)
      : {}
  const categories = { ...DEFAULT_CATEGORIES }
  for (const { key } of ALERT_CATEGORIES) {
    if (typeof storedCategories[key] === "boolean") {
      categories[key] = storedCategories[key]
    }
  }
  const storedQuietHours =
    stored.quiet_hours && typeof stored.quiet_hours === "object"
      ? (stored.quiet_hours as Record<string, unknown>)
      : {}
  const quiet_hours = {
    start:
      typeof storedQuietHours.start === "string"
        ? storedQuietHours.start
        : DEFAULT_QUIET_HOURS.start,
    end:
      typeof storedQuietHours.end === "string"
        ? storedQuietHours.end
        : DEFAULT_QUIET_HOURS.end,
  }
  return { categories, quiet_hours }
}

// Keyed by the saved value, same pattern as VipSendersCard/
// ImportantSendersForm. **LATER** (docs/design/ui-review-decisions.md
// "Inbox"): actually sending these alerts and their inline actions — this
// card only stores what the owner can already see and change.
function TelegramAlertsFields({
  agent,
  config,
}: {
  agent: AgentPublic
  config: TelegramAlertsConfig
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [categories, setCategories] = useState(config.categories)
  const [quietHours, setQuietHours] = useState(config.quiet_hours)
  const save = useMutation({
    mutationFn: (telegram_alerts: TelegramAlertsConfig) =>
      AgentsService.updateAgent({
        path: { agent_id: agent.id },
        body: { config: { ...agent.config, telegram_alerts } },
      }),
    onSuccess: () => showSuccessToast("Telegram alert settings saved"),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["agents", agent.id] }),
  })

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate({ categories, quiet_hours: quietHours })
      }}
    >
      <ul className="flex flex-col gap-2">
        {ALERT_CATEGORIES.map(({ key, label }) => (
          <li key={key} className="flex items-center justify-between gap-3">
            <label htmlFor={`telegram-alert-${key}`} className="text-sm">
              {label}
            </label>
            <Switch
              id={`telegram-alert-${key}`}
              checked={categories[key]}
              onCheckedChange={(checked) =>
                setCategories((prev) => ({ ...prev, [key]: checked }))
              }
            />
          </li>
        ))}
      </ul>
      <div className="flex items-center gap-2 text-sm">
        <label htmlFor="telegram-quiet-start" className="shrink-0">
          Quiet hours
        </label>
        <input
          id="telegram-quiet-start"
          type="time"
          value={quietHours.start}
          onChange={(event) =>
            setQuietHours((prev) => ({ ...prev, start: event.target.value }))
          }
          className="min-h-9 rounded-md border border-input bg-background px-2"
        />
        <span>to</span>
        <input
          id="telegram-quiet-end"
          aria-label="Quiet hours end"
          type="time"
          value={quietHours.end}
          onChange={(event) =>
            setQuietHours((prev) => ({ ...prev, end: event.target.value }))
          }
          className="min-h-9 rounded-md border border-input bg-background px-2"
        />
      </div>
      <Button
        type="submit"
        size="sm"
        className="min-h-11 self-start"
        disabled={save.isPending}
      >
        Save
      </Button>
    </form>
  )
}

/** Lavender-tint card (issue #61, ADR 0021 "card mixing"): which
 * categories ping Telegram and when not to. Storage only for now — see
 * TelegramAlertsFields' doc comment. */
export function TelegramAlertsCard({ agent }: { agent: AgentPublic }) {
  const config = readConfig(agent)
  return (
    <div
      className="flex flex-col gap-1 rounded-3xl p-4 md:p-[22px]"
      style={{ backgroundColor: "#EDE9FE", color: "#4C1D95" }}
    >
      <h2 className="mb-1 text-lg font-bold tracking-tight">Telegram alerts</h2>
      <p className="mb-2 text-sm text-[#5B21B6]/80">
        Stored for later — sending these alerts isn't built yet.
      </p>
      <TelegramAlertsFields
        key={JSON.stringify(config)}
        agent={agent}
        config={config}
      />
    </div>
  )
}
