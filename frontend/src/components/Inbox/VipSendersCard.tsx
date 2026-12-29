import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import type { AgentPublic } from "@/client"
import { AgentsService } from "@/client"
import { toList } from "@/components/Agents/FlorentinoPanel"
import { Button } from "@/components/ui/button"
import {
  DarkSectionCard,
  DarkSectionCardHeader,
} from "@/components/ui/dark-section-card"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import { configSenderList } from "@/lib/mailCategory"
import { handleError } from "@/utils"

// Keyed by the saved value so a background refetch never resets what the
// owner is typing, same pattern as Pat's existing Important senders form
// (components/Agents/PatMailList.tsx) — a separate config key and a
// separate feature: `vip_senders` stars/sorts/filters mail here and feeds
// Today's "Needs you" line, `important_senders` only steers classification.
function VipSendersFields({
  agent,
  senders,
}: {
  agent: AgentPublic
  senders: string[]
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [value, setValue] = useState(senders.join(", "))
  const save = useMutation({
    mutationFn: (vip_senders: string[]) =>
      AgentsService.updateAgent({
        path: { agent_id: agent.id },
        body: { config: { ...agent.config, vip_senders } },
      }),
    onSuccess: () => showSuccessToast("VIP senders saved"),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["agents", agent.id] }),
  })

  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate(toList(value))
      }}
    >
      <label htmlFor="inbox-vip-senders" className="sr-only">
        VIP senders
      </label>
      <Input
        id="inbox-vip-senders"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        placeholder="e.g. boss@example.com, @company.com"
        className="border-white/20 bg-white/10 text-white placeholder:text-white/50"
      />
      <Button
        type="submit"
        size="sm"
        variant="secondary"
        className="min-h-11 self-start"
        disabled={save.isPending}
      >
        Save
      </Button>
    </form>
  )
}

/** Dark card (ADR 0021, issue #61): a person or a whole domain ("@company.
 * com") gets a star, top sort order and its own filter in the mail list,
 * and a line in Today's "Needs you". */
export function VipSendersCard({ agent }: { agent: AgentPublic }) {
  const senders = configSenderList(agent.config.vip_senders)
  return (
    <DarkSectionCard section="inbox">
      <DarkSectionCardHeader title="VIP senders" />
      <p className="mb-2 text-sm text-white/70">
        Mail from one of these always gets a star, sorts to the top, and shows
        up in Today.
      </p>
      <VipSendersFields
        key={senders.join(",")}
        agent={agent}
        senders={senders}
      />
    </DarkSectionCard>
  )
}
