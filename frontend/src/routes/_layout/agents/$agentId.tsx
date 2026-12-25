import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Suspense, useState } from "react"

import type { AgentRunWithSteps } from "@/client"
import { AgentsService } from "@/client"
import { FlorentinoPanel } from "@/components/Agents/FlorentinoPanel"
import { LastFailureBanner } from "@/components/Agents/LastFailureBanner"
import { PatMailList } from "@/components/Agents/PatMailList"
import { QueryErrorCard } from "@/components/Common/QueryErrorCard"
import { MourinhoPanel } from "@/components/Mourinho/MourinhoPanel"
import { Badge } from "@/components/ui/badge"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { useDeveloperMode } from "@/hooks/useDeveloperMode"
import { usePendingApprovals } from "@/hooks/usePendingApprovals"
import { formatRelativeTime } from "@/lib/format"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"

function agentQueryOptions(agentId: string) {
  return {
    queryKey: ["agents", agentId],
    queryFn: async () =>
      (await AgentsService.readAgent({ path: { agent_id: agentId } })).data,
  }
}

function agentRunsQueryOptions(agentId: string) {
  return {
    queryKey: ["agents", agentId, "runs"],
    queryFn: async () =>
      (
        await AgentsService.readAgentRuns({
          path: { agent_id: agentId },
          query: { limit: 20 },
        })
      ).data,
  }
}

function runDetailQueryOptions(runId: string) {
  return {
    queryKey: ["agents", "runs", runId],
    queryFn: async () =>
      (await AgentsService.readAgentRun({ path: { run_id: runId } })).data,
  }
}

function RunStepsList({ run }: { run: AgentRunWithSteps }) {
  const { enabled: developerMode } = useDeveloperMode()
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h3 className="text-sm font-medium text-muted-foreground">Steps</h3>
        <ul className="mt-2 flex flex-col gap-2">
          {run.steps.map((step) => (
            <li
              key={step.id}
              className="flex items-center justify-between text-sm"
            >
              <span>{step.name}</span>
              <Badge
                variant={step.status === "failed" ? "destructive" : "secondary"}
              >
                {step.status}
              </Badge>
            </li>
          ))}
        </ul>
      </div>
      {run.proposed_actions.length > 0 && (
        <div>
          <h3 className="text-sm font-medium text-muted-foreground">
            Proposed actions
          </h3>
          <ul className="mt-2 flex flex-col gap-2">
            {run.proposed_actions.map((action) => (
              <li
                key={action.id}
                className="flex items-center justify-between text-sm"
              >
                <span>{action.action_type}</span>
                <Badge
                  variant={
                    action.decision === "denied" ? "destructive" : "secondary"
                  }
                >
                  {action.decision}
                </Badge>
              </li>
            ))}
          </ul>
        </div>
      )}
      {developerMode && run.output && (
        <div>
          <h3 className="text-sm font-medium text-muted-foreground">Output</h3>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-muted p-3 text-xs">
            {JSON.stringify(run.output, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}

function RunDetail({ runId }: { runId: string }) {
  const { data: run } = useSuspenseQuery(runDetailQueryOptions(runId))
  return <RunStepsList run={run} />
}

function AgentControls({ agentId }: { agentId: string }) {
  const queryClient = useQueryClient()
  const { data: agent } = useSuspenseQuery(agentQueryOptions(agentId))
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { enabled: developerMode } = useDeveloperMode()

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["agents", agentId] })
    queryClient.invalidateQueries({ queryKey: ["agents", agentId, "runs"] })
    queryClient.invalidateQueries({ queryKey: ["agents", "overview"] })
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

  return (
    <div className="flex flex-wrap items-center gap-2">
      <LoadingButton
        size="sm"
        loading={runNow.isPending}
        disabled={agent.status === "running"}
        onClick={() => runNow.mutate()}
      >
        Run now
      </LoadingButton>
      <LoadingButton
        size="sm"
        variant="outline"
        loading={toggleStatus.isPending}
        disabled={agent.status === "running"}
        onClick={() =>
          toggleStatus.mutate(agent.status === "paused" ? "idle" : "paused")
        }
      >
        {agent.status === "paused" ? "Resume" : "Pause"}
      </LoadingButton>
      {developerMode && (
        <LoadingButton
          size="sm"
          variant="outline"
          loading={toggleMode.isPending}
          onClick={() =>
            toggleMode.mutate(agent.mode === "live" ? "dry_run" : "live")
          }
        >
          Switch to {agent.mode === "live" ? "dry run" : "live"}
        </LoadingButton>
      )}
    </div>
  )
}

function AgentApprovalsLink({ agentId }: { agentId: string }) {
  const { count } = usePendingApprovals(agentId)
  return (
    <Link
      to="/agents/approvals"
      search={{ agent: agentId }}
      className="text-sm font-medium text-muted-foreground hover:text-foreground"
    >
      {count > 0 ? `Approvals (${count} pending)` : "Approvals"}
    </Link>
  )
}

function AgentDetailContent({ agentId }: { agentId: string }) {
  const { data: agent } = useSuspenseQuery(agentQueryOptions(agentId))
  const { data: runs } = useSuspenseQuery(agentRunsQueryOptions(agentId))
  const [selectedRunId, setSelectedRunId] = useState(runs.data[0]?.id)
  const { enabled: developerMode } = useDeveloperMode()

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{agent.name}</h1>
          {agent.description && (
            <p className="text-muted-foreground">{agent.description}</p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <AgentApprovalsLink agentId={agentId} />
          <Badge
            variant={agent.status === "error" ? "destructive" : "secondary"}
          >
            {agent.status}
          </Badge>
          <Badge variant="outline">
            {agent.mode === "live" ? "Live" : "Dry run"}
          </Badge>
        </div>
      </div>

      <LastFailureBanner agent={agent} mostRecentRun={runs.data[0]} />

      <Suspense fallback={<Skeleton className="h-9 w-64" />}>
        <AgentControls agentId={agentId} />
      </Suspense>

      {agent.slug === "pat" && <PatMailList agent={agent} />}
      {agent.slug === "florentino" && <FlorentinoPanel />}
      {agent.slug === "mourinho" && <MourinhoPanel />}

      <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
        <div className="flex flex-col gap-2">
          <h2 className="text-sm font-medium text-muted-foreground">
            Run history
          </h2>
          <ul className="flex flex-col gap-1">
            {runs.data.length === 0 && (
              <li className="text-sm text-muted-foreground">No runs yet.</li>
            )}
            {runs.data.map((run) => (
              <li key={run.id}>
                <button
                  type="button"
                  data-run-id={run.id}
                  onClick={() => setSelectedRunId(run.id)}
                  className={cn(
                    "flex w-full flex-col items-start rounded-lg p-2 text-left text-sm hover:bg-accent",
                    selectedRunId === run.id && "bg-accent",
                  )}
                >
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="capitalize">{run.trigger}</span>
                    <Badge
                      variant={
                        run.status === "failed" ? "destructive" : "secondary"
                      }
                    >
                      {run.status}
                    </Badge>
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {formatRelativeTime(run.started_at)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div>
          {selectedRunId ? (
            <QueryErrorCard>
              <Suspense fallback={<Skeleton className="h-48 w-full" />}>
                <RunDetail runId={selectedRunId} />
              </Suspense>
            </QueryErrorCard>
          ) : (
            <p className="text-sm text-muted-foreground">
              Select a run to see its details.
            </p>
          )}
        </div>
      </div>

      {developerMode && (
        <div>
          <h2 className="text-sm font-medium text-muted-foreground">Config</h2>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-muted p-3 text-xs">
            {JSON.stringify(
              {
                schedule: agent.schedule,
                config: agent.config,
                autonomy: agent.autonomy,
              },
              null,
              2,
            )}
          </pre>
        </div>
      )}
    </div>
  )
}

function AgentDetailFallback() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton className="h-9 w-64" />
      <Skeleton className="h-64 w-full" />
    </div>
  )
}

function AgentDetail() {
  const { agentId } = Route.useParams()
  return (
    <QueryErrorCard>
      <Suspense fallback={<AgentDetailFallback />}>
        <AgentDetailContent agentId={agentId} />
      </Suspense>
    </QueryErrorCard>
  )
}

export const Route = createFileRoute("/_layout/agents/$agentId")({
  component: AgentDetail,
})
