import { useMutation, useQueryClient } from "@tanstack/react-query"

import type { AgentPublic } from "@/client"
import { AgentsService } from "@/client"
import { ConfirmControlButton } from "@/components/Agents/ConfirmControlButton"
import useCustomToast from "@/hooks/useCustomToast"
import { useDeveloperMode } from "@/hooks/useDeveloperMode"
import { handleError } from "@/utils"

interface AgentControlsProps {
  agent: AgentPublic
}

/**
 * Run now / Pause / mode controls for one agent — shared by the agent
 * detail page and the Agents overview's Controls card. Every action
 * confirms first (docs/design/ui-review-decisions.md, Agents section).
 */
function AgentControls({ agent }: AgentControlsProps) {
  const agentId = agent.id
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { enabled: developerMode } = useDeveloperMode()

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["agents", agentId] })
    queryClient.invalidateQueries({ queryKey: ["agents", agentId, "runs"] })
    queryClient.invalidateQueries({ queryKey: ["agents", "overview"] })
    queryClient.invalidateQueries({ queryKey: ["agents", "timeline"] })
  }

  const runNow = useMutation({
    mutationFn: () =>
      AgentsService.runAgentNow({ path: { agent_id: agentId } }),
    onSuccess: () => {
      showSuccessToast("Run started")
      invalidate()
    },
    onError: (err: Error) => handleError.call(showErrorToast, err),
  })

  const toggleStatus = useMutation({
    mutationFn: (status: "idle" | "paused") =>
      AgentsService.updateAgent({
        path: { agent_id: agentId },
        body: { status },
      }),
    onSuccess: () => {
      showSuccessToast("Agent updated")
      invalidate()
    },
    onError: (err: Error) => handleError.call(showErrorToast, err),
  })

  const toggleMode = useMutation({
    mutationFn: (mode: "dry_run" | "live") =>
      AgentsService.updateAgent({
        path: { agent_id: agentId },
        body: { mode },
      }),
    onSuccess: () => {
      showSuccessToast("Agent updated")
      invalidate()
    },
    onError: (err: Error) => handleError.call(showErrorToast, err),
  })

  const isPaused = agent.status === "paused"
  const isLive = agent.mode === "live"

  return (
    <div className="flex flex-wrap items-center gap-2">
      <ConfirmControlButton
        label="Run now"
        title={`Run ${agent.name} now`}
        description={`This starts ${agent.name}'s run immediately, outside its normal schedule.`}
        confirmLabel="Run now"
        loading={runNow.isPending}
        disabled={agent.status === "running"}
        onConfirm={() => runNow.mutate()}
      />
      <ConfirmControlButton
        label={isPaused ? "Resume" : "Pause"}
        title={isPaused ? `Resume ${agent.name}` : `Pause ${agent.name}`}
        description={
          isPaused
            ? `${agent.name} will go back to running on its normal schedule.`
            : `${agent.name} will stop running, including its normal schedule, until you resume it.`
        }
        confirmLabel={isPaused ? "Resume" : "Pause"}
        loading={toggleStatus.isPending}
        disabled={agent.status === "running"}
        onConfirm={() => toggleStatus.mutate(isPaused ? "idle" : "paused")}
      />
      {developerMode && (
        <ConfirmControlButton
          label={`Switch to ${isLive ? "dry run" : "live"}`}
          title={`Switch ${agent.name} to ${isLive ? "dry run" : "live"}`}
          description={
            isLive
              ? `${agent.name}'s proposed actions will go back to being simulated, not actually carried out.`
              : `${agent.name}'s proposed actions will start actually being carried out, subject to its own approval rules.`
          }
          confirmLabel="Switch"
          variant={isLive ? "outline" : "destructive"}
          loading={toggleMode.isPending}
          onConfirm={() => toggleMode.mutate(isLive ? "dry_run" : "live")}
        />
      )}
    </div>
  )
}

export { AgentControls }
