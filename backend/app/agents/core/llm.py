"""Sensitivity routing: where an agent's LLM call is actually allowed to go.

Public data (job postings, weather classification, agent health data)
may go to the hosted provider, synchronously. Private data (mail, health,
the CV — docs/agents/architecture.md §5) never does: it's queued as an `LlmJob` for the
local worker instead, and `request_completion` returns `None`
immediately — nothing in this block needs a private call to finish
within the same run, so there's nothing to block on. See
docs/decisions/0010-llm-provider-strategy.md.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlmodel import Session, col, select, update

from app.agents.models import Agent, AgentRun, LlmCall, LlmJob, MailMessage
from app.agents.providers.base import LLMProvider, ResponseModelT, StructuredResult
from app.agents.providers.hosted import GeminiProvider
from app.core.config import settings
from app.models import get_datetime_utc

Sensitivity = Literal["public", "private"]

# What to do once a private job the local worker completed has a result,
# keyed by the `purpose` it was enqueued with. Mirrors
# app.agents.core.registry's agent registry: the handler lives with the
# feature that needs it (e.g. app.agents.florentino.facts), not here.
LlmJobHandler = Callable[[Session, LlmJob], None]
_llm_job_handlers: dict[str, LlmJobHandler] = {}


def register_llm_job_handler(purpose: str) -> Callable[[LlmJobHandler], LlmJobHandler]:
    def decorator(handler: LlmJobHandler) -> LlmJobHandler:
        if purpose in _llm_job_handlers:
            raise ValueError(f"LLM job purpose '{purpose}' is already registered")
        _llm_job_handlers[purpose] = handler
        return handler

    return decorator


def get_llm_job_handler(purpose: str | None) -> LlmJobHandler | None:
    return _llm_job_handlers.get(purpose) if purpose else None


_hosted_provider: LLMProvider = GeminiProvider()

# A claimed job whose worker hasn't completed it within the lease is
# assumed abandoned (the worker died, lost the network, was restarted)
# and goes back to the queue. Generous next to a local model's latency
# for one structured call; short enough that a stuck job is noticed the
# same day.
LLM_JOB_LEASE_MINUTES = 10
# Lease expiries before giving up: a job that keeps killing its worker
# (say, a prompt that crashes the model) must not loop forever.
LLM_JOB_MAX_ATTEMPTS = 3


def request_completion(
    session: Session,
    agent: Agent,
    run: AgentRun,
    *,
    prompt: str,
    response_model: type[ResponseModelT],
    sensitivity: Sensitivity,
) -> ResponseModelT | None:
    if sensitivity == "private":
        enqueue_llm_job(session, agent, run, prompt, response_model)
        return None
    result = _hosted_provider.complete(prompt, response_model=response_model)
    _log_llm_call(session, run, _hosted_provider.name, result)
    return result.data if result is not None else None


def enqueue_llm_job(
    session: Session,
    agent: Agent,
    run: AgentRun,
    prompt: str,
    response_model: type[BaseModel],
    *,
    purpose: str | None = None,
    context: dict[str, Any] | None = None,
) -> LlmJob:
    job = LlmJob(
        agent_id=agent.id,
        run_id=run.id,
        prompt=prompt,
        response_schema=response_model.model_json_schema(),
        purpose=purpose,
        context=context,
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def claim_next_llm_job(session: Session, now: datetime | None = None) -> LlmJob | None:
    """Claims the oldest pending job for the local worker, after first
    reclaiming claims whose lease has run out (`reclaim_stale_llm_jobs`).

    Same conditional-`UPDATE` pattern as
    `app.agents.core.runner._claim_agent`: whichever caller's `UPDATE`
    actually matches the row wins. There's only ever one worker process
    in practice, but this keeps a second one from double-claiming instead
    of relying on that staying true.
    """
    now = now or get_datetime_utc()
    reclaim_stale_llm_jobs(session, now)
    pending = session.exec(
        select(LlmJob)
        .where(col(LlmJob.status) == "pending")
        .order_by(col(LlmJob.created_at))
    ).first()
    if pending is None:
        session.commit()  # keep what the reclaim did
        return None
    result = session.exec(
        update(LlmJob)
        .where(col(LlmJob.id) == pending.id)
        .where(col(LlmJob.status) == "pending")
        .values(status="claimed", claimed_at=now)
    )
    if result.rowcount != 1:
        session.commit()
        return None
    session.commit()
    session.refresh(pending)
    return pending


def reclaim_stale_llm_jobs(session: Session, now: datetime) -> None:
    """Puts claims older than the lease back in the queue, or fails them
    once they have expired `LLM_JOB_MAX_ATTEMPTS` times. `attempts` counts
    expired leases, not claims. Both are conditional `UPDATE`s on
    `status='claimed'` and the stale `claimed_at`, so a completion that
    lands at the same moment wins or loses cleanly — never both. Doesn't
    commit: `claim_next_llm_job` commits it with the claim.
    """
    cutoff = now - timedelta(minutes=LLM_JOB_LEASE_MINUTES)
    stale = (
        col(LlmJob.status) == "claimed",
        col(LlmJob.claimed_at) < cutoff,
    )
    session.exec(
        update(LlmJob)
        .where(*stale, col(LlmJob.attempts) >= LLM_JOB_MAX_ATTEMPTS - 1)
        .values(
            status="failed",
            attempts=col(LlmJob.attempts) + 1,
            error=f"lease expired after {LLM_JOB_MAX_ATTEMPTS} attempts",
            completed_at=now,
        )
    )
    session.exec(
        update(LlmJob)
        .where(*stale, col(LlmJob.attempts) < LLM_JOB_MAX_ATTEMPTS - 1)
        .values(status="pending", claimed_at=None, attempts=col(LlmJob.attempts) + 1)
    )


LocalWorkItemKind = Literal["llm_job", "mail_draft"]


@dataclass
class LocalWorkerHealth:
    # The oldest still-waiting item's timestamp across both sources below,
    # or `None` if nothing is waiting — set regardless of `offline`, so a
    # caller can show "oldest pending: Nh" before it actually crosses the
    # threshold too.
    pending_since: datetime | None
    offline: bool
    # Which item pending_since belongs to, so a caller (Centinela) can
    # tell this episode apart from the next one once it's resolved.
    kind: LocalWorkItemKind | None = None
    item_id: Any | None = None


def check_local_worker_health(
    session: Session,
    now: datetime | None = None,
    *,
    threshold: timedelta | None = None,
) -> LocalWorkerHealth:
    """Whether "the local worker" — either of the two scripts that only
    make progress while the owner's own machine runs them
    (`worker/ollama_worker.py`'s job queue, `worker/pat_mail_worker.py`'s
    Gmail writes) — looks offline: the oldest private `LlmJob` still
    "pending" (never even claimed once), or the oldest Pat draft
    "approved" (waiting for the worker to write it to Gmail), has waited
    longer than `threshold`. Whichever of the two is older decides both
    `pending_since` and `offline` — "at least one of them" is exactly
    "the older of the two exceeds the threshold". A job stuck "claimed"
    is a different, already-handled case (`reclaim_stale_llm_jobs`'s own
    much shorter lease) — this is about the worker not running at all,
    not one slow or crashed job. Default threshold:
    `settings.LOCAL_WORKER_OFFLINE_HOURS`.
    """
    now = now or get_datetime_utc()
    if threshold is None:
        threshold = timedelta(hours=settings.LOCAL_WORKER_OFFLINE_HOURS)

    oldest_pending = session.exec(
        select(LlmJob)
        .where(col(LlmJob.status) == "pending")
        .order_by(col(LlmJob.created_at))
    ).first()
    oldest_draft = session.exec(
        select(MailMessage)
        .where(col(MailMessage.draft_status) == "approved")
        .order_by(col(MailMessage.draft_approved_at))
    ).first()

    candidates: list[tuple[datetime, LocalWorkItemKind, Any]] = []
    if oldest_pending is not None:
        candidates.append((oldest_pending.created_at, "llm_job", oldest_pending.id))
    if oldest_draft is not None and oldest_draft.draft_approved_at is not None:
        candidates.append(
            (oldest_draft.draft_approved_at, "mail_draft", oldest_draft.id)
        )
    if not candidates:
        return LocalWorkerHealth(pending_since=None, offline=False)

    since, kind, item_id = min(candidates, key=lambda c: c[0])
    return LocalWorkerHealth(
        pending_since=since,
        offline=now - since >= threshold,
        kind=kind,
        item_id=item_id,
    )


def count_pending_llm_jobs(session: Session) -> int:
    """How many `LlmJob` rows are still waiting on the worker right now
    (never completed), for the Agents "Your PC" card's queue length."""
    return len(
        session.exec(
            select(LlmJob).where(col(LlmJob.status).in_(["pending", "claimed"]))
        ).all()
    )


# Mirrors frontend/src/lib/agentErrorCatalogue.ts's WORKER_DEPENDENT_SLUGS —
# kept in sync by hand, same as every other cross-language constant in this
# codebase (there is no shared build step between the two).
WORKER_DEPENDENT_AGENT_SLUGS = {"pat", "florentino", "mourinho"}


def count_missed_runs_last_7_days(session: Session, now: datetime | None = None) -> int:
    """Scheduled runs of a worker-dependent agent that ended `failed` in
    the last 7 days — a real, computed signal, not "never fired at all"
    (which would need walking each agent's cron schedule day by day).
    """
    now = now or get_datetime_utc()
    since = now - timedelta(days=7)
    worker_agents = session.exec(
        select(Agent).where(col(Agent.slug).in_(WORKER_DEPENDENT_AGENT_SLUGS))
    ).all()
    if not worker_agents:
        return 0
    agent_ids = [a.id for a in worker_agents]
    return len(
        session.exec(
            select(AgentRun).where(
                col(AgentRun.agent_id).in_(agent_ids),
                AgentRun.trigger == "schedule",
                AgentRun.status == "failed",
                col(AgentRun.started_at) >= since,
            )
        ).all()
    )


def complete_llm_job(
    session: Session,
    job: LlmJob,
    *,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> LlmJob:
    job.status = "failed" if error is not None else "done"
    job.result = result
    job.error = error
    job.completed_at = get_datetime_utc()
    session.add(job)
    session.commit()
    session.refresh(job)
    if handler := get_llm_job_handler(job.purpose):
        handler(session, job)
    return job


def _log_llm_call(
    session: Session,
    run: AgentRun,
    provider_name: str,
    result: StructuredResult[ResponseModelT] | None,
) -> None:
    call = LlmCall(
        run_id=run.id,
        provider=provider_name,
        model=result.model if result else "unknown",
        input_tokens=result.input_tokens if result else 0,
        output_tokens=result.output_tokens if result else 0,
        latency_ms=result.latency_ms if result else 0,
    )
    session.add(call)
    session.commit()
