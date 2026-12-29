import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { AgentsService, TasksService } from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import { TintCard, TintCardHeader } from "@/components/ui/tint-card"
import useCustomToast from "@/hooks/useCustomToast"
import { MIN_RELIABLE_OFFERS, skillShare } from "@/lib/skillsDemand"
import { handleError } from "@/utils"

function skillsDemandQueryOptions() {
  return {
    queryKey: ["florentino", "skills-demand"],
    queryFn: async () => (await AgentsService.skillsDemand()).data,
  }
}

/** Work's one light-tint card (ADR 0021): what matching offers ask for,
 * split into what the CV already covers and what it's missing
 * (docs/design/ui-review-decisions.md "Work"). Reads Florentino's existing
 * per-offer fit_explanation, no new matching logic. */
export function SkillsDemandCard() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data, isPending, isError, refetch } = useQuery(
    skillsDemandQueryOptions(),
  )

  const addLearningTask = useMutation({
    mutationFn: (skill: string) =>
      TasksService.createTask({
        body: { title: `Learn ${skill}`, priority: "low", life_area: "study" },
      }),
    onSuccess: () => {
      showSuccessToast("Added to Plan")
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const skills = data?.data ?? []
  const countedOffers = data?.counted_offers ?? 0
  const gaps = skills.filter((s) => !s.on_cv)
  const onCv = skills.filter((s) => s.on_cv)

  return (
    <TintCard
      section="work"
      className="min-h-0 flex-1 overflow-hidden lg:flex-1"
    >
      <TintCardHeader title="What the market asks for" />
      <div className="rd-scroll-thin min-h-0 flex-1 overflow-y-auto">
        {isPending ? (
          <div className="h-20 animate-pulse rounded-2xl bg-white/40" />
        ) : isError ? (
          <div className="flex items-center gap-3 text-sm">
            <span>Couldn't load this.</span>
            <button
              type="button"
              onClick={() => refetch()}
              className="min-h-11 font-semibold underline underline-offset-4"
            >
              Retry
            </button>
          </div>
        ) : skills.length === 0 ? (
          <p className="text-sm">
            No matching offers yet. Track one to see what it asks for.
          </p>
        ) : (
          <div className="flex flex-col gap-3">
            {countedOffers < MIN_RELIABLE_OFFERS && (
              <p className="text-xs">
                Based on only {countedOffers} tracked offer
                {countedOffers === 1 ? "" : "s"} — percentages will be more
                reliable once you've tracked more.
              </p>
            )}
            {gaps.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <p className="text-xs font-semibold uppercase tracking-wide">
                  Gap
                </p>
                <ul className="flex flex-col gap-1.5">
                  {gaps.slice(0, 5).map((skill) => (
                    <li
                      key={skill.skill}
                      className="flex min-h-11 items-center justify-between gap-2 rounded-full bg-white px-3.5 py-1.5 text-sm"
                    >
                      <span>
                        {skill.skill} · {skillShare(countedOffers, skill.count)}
                      </span>
                      <LoadingButton
                        loading={addLearningTask.isPending}
                        onClick={() => addLearningTask.mutate(skill.skill)}
                        className="h-8 shrink-0 rounded-full bg-rd-work-accent px-3 text-xs font-semibold text-white hover:bg-rd-work-accent/90"
                      >
                        Add learning task
                      </LoadingButton>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {onCv.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <p className="text-xs font-semibold uppercase tracking-wide">
                  On your CV
                </p>
                <ul className="flex flex-wrap gap-1.5">
                  {onCv.slice(0, 8).map((skill) => (
                    <li
                      key={skill.skill}
                      className="rounded-full bg-white px-3 py-1 text-xs font-medium"
                    >
                      {skill.skill} · {skillShare(countedOffers, skill.count)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </TintCard>
  )
}
