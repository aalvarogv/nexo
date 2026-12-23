"""Sensitivity routing: where an agent's LLM call is actually allowed to go.

Public data (job postings, weather classification, agent health data)
may go to the hosted provider, synchronously. Private data (mail, health,
the CV — docs/agents/architecture.md §5) never does: it's queued as an `LlmJob` for the
local worker instead, and `request_completion` returns `None`
immediately — nothing in this block needs a private call to finish
within the same run, so there's nothing to block on. See
docs/decisions/0010-llm-provider-strategy.md.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlmodel import Session, col, select, update

from app.agents.models import Agent, AgentRun, LlmCall, LlmJob
from app.agents.providers.base import LLMProvider, ResponseModelT, StructuredResult
from app.agents.providers.hosted import GeminiProvider
from app.models import get_datetime_utc

Sensitivity = Literal["public", "private"]

_hosted_provider: LLMProvider = GeminiProvider()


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
) -> LlmJob:
    job = LlmJob(
        agent_id=agent.id,
        run_id=run.id,
        prompt=prompt,
        response_schema=response_model.model_json_schema(),
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def claim_next_llm_job(session: Session, now: datetime | None = None) -> LlmJob | None:
    """Claims the oldest pending job for the local worker.

    Same conditional-`UPDATE` pattern as
    `app.agents.core.runner._claim_agent`: whichever caller's `UPDATE`
    actually matches the row wins. There's only ever one worker process
    in practice, but this keeps a second one from double-claiming instead
    of relying on that staying true.
    """
    now = now or get_datetime_utc()
    pending = session.exec(
        select(LlmJob)
        .where(col(LlmJob.status) == "pending")
        .order_by(col(LlmJob.created_at))
    ).first()
    if pending is None:
        return None
    result = session.exec(
        update(LlmJob)
        .where(col(LlmJob.id) == pending.id)
        .where(col(LlmJob.status) == "pending")
        .values(status="claimed", claimed_at=now)
    )
    if result.rowcount != 1:
        return None
    session.commit()
    session.refresh(pending)
    return pending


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
