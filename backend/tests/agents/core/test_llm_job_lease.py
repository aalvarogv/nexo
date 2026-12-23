"""A claimed `LlmJob` whose worker dies must not stay claimed forever."""

from datetime import timedelta

from pydantic import BaseModel
from sqlmodel import Session

from app.agents.core.llm import (
    LLM_JOB_LEASE_MINUTES,
    LLM_JOB_MAX_ATTEMPTS,
    claim_next_llm_job,
    enqueue_llm_job,
)
from app.agents.models import AgentRun, LlmJob
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _Answer(BaseModel):
    label: str


def _claimed_job(db: Session, minutes_ago: float, attempts: int = 0) -> LlmJob:
    agent = create_test_agent(db)
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    job = enqueue_llm_job(db, agent, run, "classify this", _Answer)
    job.status = "claimed"
    job.claimed_at = get_datetime_utc() - timedelta(minutes=minutes_ago)
    job.attempts = attempts
    db.add(job)
    db.commit()
    return job


def test_a_claim_past_its_lease_goes_back_to_pending_and_can_be_claimed(
    db: Session,
) -> None:
    job = _claimed_job(db, minutes_ago=LLM_JOB_LEASE_MINUTES + 1)

    # The reclaim runs as part of the next claim.
    claim_next_llm_job(db)

    db.refresh(job)
    assert job.attempts == 1
    # Either still pending (another queued job was older) or re-claimed
    # just now by this very call — never left on the stale claim.
    assert job.status in ("pending", "claimed")
    if job.status == "claimed":
        assert job.claimed_at is not None
        assert job.claimed_at > get_datetime_utc() - timedelta(minutes=1)


def test_a_job_whose_lease_keeps_expiring_ends_as_failed(db: Session) -> None:
    job = _claimed_job(
        db,
        minutes_ago=LLM_JOB_LEASE_MINUTES + 1,
        attempts=LLM_JOB_MAX_ATTEMPTS - 1,
    )

    claim_next_llm_job(db)

    db.refresh(job)
    assert job.status == "failed"
    assert job.attempts == LLM_JOB_MAX_ATTEMPTS
    assert job.error == f"lease expired after {LLM_JOB_MAX_ATTEMPTS} attempts"
    assert job.completed_at is not None


def test_three_expiries_in_a_row_fail_the_job(db: Session) -> None:
    job = _claimed_job(db, minutes_ago=0)
    now = get_datetime_utc()

    for expiry in range(1, LLM_JOB_MAX_ATTEMPTS + 1):
        # Each round: the lease runs out, the next claim reclaims it.
        now += timedelta(minutes=LLM_JOB_LEASE_MINUTES + 1)
        db.refresh(job)
        if job.status == "pending":
            job.status = "claimed"
            job.claimed_at = now - timedelta(minutes=LLM_JOB_LEASE_MINUTES + 1)
            db.add(job)
            db.commit()
        claim_next_llm_job(db, now)
        db.refresh(job)
        assert job.attempts == expiry

    assert job.status == "failed"


def test_a_claim_within_its_lease_is_left_alone(db: Session) -> None:
    job = _claimed_job(db, minutes_ago=2)

    claim_next_llm_job(db)

    db.refresh(job)
    assert job.status == "claimed"
    assert job.attempts == 0
