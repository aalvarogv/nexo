import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import { AgentsService } from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import { SurfaceCard, SurfaceCardHeader } from "@/components/ui/surface-card"
import { useAgentBySlug } from "@/hooks/useAgentBySlug"
import useCustomToast from "@/hooks/useCustomToast"
import { formatWeekdayShort } from "@/lib/format"
import { handleError } from "@/utils"

function planQueryOptions() {
  return {
    queryKey: ["mourinho", "plan"],
    queryFn: async () => (await AgentsService.readPlan()).data,
  }
}

export function ContentPlanCard() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const mourinho = useAgentBySlug("mourinho")
  const {
    data: plan,
    isPending,
    isError,
    refetch,
  } = useQuery(planQueryOptions())

  const approve = useMutation({
    mutationFn: (slotId: string) =>
      AgentsService.updateSlot({
        path: { slot_id: slotId },
        body: { status: "ready" },
      }),
    onSuccess: () => {
      showSuccessToast("Draft approved")
      queryClient.invalidateQueries({ queryKey: ["mourinho", "plan"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  // The generated client turns a `null` body (no plan exists yet) into
  // `{}`, not `null` — so `plan.data` itself may be missing even once
  // `plan` is truthy.
  const slots = plan?.data ?? []
  const needsReview = slots.find((slot) => slot.status === "drafted")

  return (
    <SurfaceCard className="lg:flex-1">
      <SurfaceCardHeader
        title="LinkedIn this week"
        trailing={
          <span className="rounded-full bg-rd-work-tint px-2.5 py-1 text-xs font-semibold text-rd-work-strong">
            Mourinho
          </span>
        }
      />
      {isPending ? (
        <div className="h-24 animate-pulse rounded-2xl bg-rd-divider" />
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm text-rd-muted">
          <span>Couldn't load this week's plan.</span>
          <button
            type="button"
            onClick={() => refetch()}
            className="min-h-11 font-semibold text-rd-ink underline underline-offset-4"
          >
            Retry
          </button>
        </div>
      ) : slots.length === 0 ? (
        <p className="text-sm text-rd-muted">No content planned yet.</p>
      ) : (
        <div className="grid grid-cols-3 gap-2">
          {slots.map((slot) => (
            <div
              key={slot.id}
              className="rounded-2xl p-3"
              style={{
                background:
                  slot.status === "published"
                    ? "var(--rd-health-tint)"
                    : "var(--rd-divider)",
              }}
            >
              <div className="text-xs font-semibold text-rd-ink">
                {formatWeekdayShort(slot.day)}
              </div>
              <div className="mt-0.5 truncate text-xs text-rd-muted">
                {slot.topic}
              </div>
              <div
                className="mt-1.5 text-[11px] font-semibold capitalize"
                style={{
                  color:
                    slot.status === "published"
                      ? "var(--rd-health-strong)"
                      : "var(--rd-work-strong)",
                }}
              >
                {slot.status}
              </div>
            </div>
          ))}
        </div>
      )}
      {needsReview?.draft && (
        <>
          <p className="whitespace-pre-line rounded-2xl bg-rd-divider p-3.5 text-sm leading-[1.55] text-rd-ink">
            {needsReview.draft}
          </p>
          <div className="flex gap-2">
            <LoadingButton
              loading={approve.isPending}
              onClick={() => approve.mutate(needsReview.id)}
              className="h-10 rounded-full bg-rd-work-accent px-4.5 text-[13px] font-semibold text-white hover:bg-rd-work-accent/90"
            >
              Approve draft
            </LoadingButton>
            {mourinho && (
              <Link
                to="/agents/$agentId"
                params={{ agentId: mourinho.id }}
                className="inline-flex h-10 items-center rounded-full bg-rd-ink px-4.5 text-[13px] font-semibold text-white"
              >
                Edit
              </Link>
            )}
          </div>
        </>
      )}
    </SurfaceCard>
  )
}
