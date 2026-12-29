from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from pydantic import BaseModel
from sqlmodel import Session, col, select

from app.agents.core.llm import (
    check_local_worker_health,
    claim_next_llm_job,
    complete_llm_job,
    count_missed_runs_last_7_days,
    count_pending_llm_jobs,
    enqueue_llm_job,
    get_llm_job_handler,
    register_llm_job_handler,
    request_completion,
)
from app.agents.models import Agent, AgentRun, LlmCall, LlmJob, MailMessage
from app.agents.providers.base import StructuredResult
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _Diagnosis(BaseModel):
    action: str


@pytest.fixture(autouse=True)
def _drain_pending_llm_jobs(db: Session) -> None:
    """The `db` fixture is session-scoped (tests/conftest.py), so jobs
    other tests leave pending would otherwise jump the queue ahead of
    the ones a test below creates for itself.
    """
    while claim_next_llm_job(db) is not None:
        pass


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def test_public_sensitivity_calls_the_hosted_provider_and_logs_an_llm_call(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    fake_result = StructuredResult(
        data=_Diagnosis(action="re_enable"),
        model="gemini-2.5-flash",
        input_tokens=12,
        output_tokens=4,
        latency_ms=250,
    )
    with patch(
        "app.agents.core.llm._hosted_provider.complete", return_value=fake_result
    ):
        data = request_completion(
            db,
            agent,
            run,
            prompt="diagnose this",
            response_model=_Diagnosis,
            sensitivity="public",
        )

    assert data == _Diagnosis(action="re_enable")
    calls = db.exec(select(LlmCall).where(col(LlmCall.run_id) == run.id)).all()
    assert len(calls) == 1
    assert calls[0].provider == "gemini"
    assert calls[0].input_tokens == 12


def test_public_sensitivity_returns_none_and_still_logs_when_the_provider_fails(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    with patch("app.agents.core.llm._hosted_provider.complete", return_value=None):
        data = request_completion(
            db,
            agent,
            run,
            prompt="diagnose this",
            response_model=_Diagnosis,
            sensitivity="public",
        )

    assert data is None
    calls = db.exec(select(LlmCall).where(col(LlmCall.run_id) == run.id)).all()
    assert len(calls) == 1
    assert calls[0].input_tokens == 0


def test_private_sensitivity_queues_a_job_and_never_calls_the_hosted_provider(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    with patch("app.agents.core.llm._hosted_provider.complete") as mock_complete:
        data = request_completion(
            db,
            agent,
            run,
            prompt="classify this private email",
            response_model=_Diagnosis,
            sensitivity="private",
        )

    assert data is None
    mock_complete.assert_not_called()
    jobs = db.exec(select(LlmJob).where(col(LlmJob.run_id) == run.id)).all()
    assert len(jobs) == 1
    assert jobs[0].status == "pending"
    assert jobs[0].response_schema == _Diagnosis.model_json_schema()


def test_claim_next_llm_job_claims_the_oldest_pending_job(db: Session) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    request_completion(
        db, agent, run, prompt="first", response_model=_Diagnosis, sensitivity="private"
    )
    request_completion(
        db,
        agent,
        run,
        prompt="second",
        response_model=_Diagnosis,
        sensitivity="private",
    )

    claimed = claim_next_llm_job(db)

    assert claimed is not None
    assert claimed.prompt == "first"
    assert claimed.status == "claimed"
    assert claimed.claimed_at is not None


def test_claim_next_llm_job_returns_none_when_nothing_is_pending(db: Session) -> None:
    assert claim_next_llm_job(db) is None


def test_complete_llm_job_marks_it_done_with_a_result(db: Session) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    request_completion(
        db, agent, run, prompt="x", response_model=_Diagnosis, sensitivity="private"
    )
    job = claim_next_llm_job(db)
    assert job is not None

    completed = complete_llm_job(db, job, result={"action": "pause"})

    assert completed.status == "done"
    assert completed.result == {"action": "pause"}
    assert completed.completed_at is not None


def test_complete_llm_job_marks_it_failed_with_an_error(db: Session) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    request_completion(
        db, agent, run, prompt="x", response_model=_Diagnosis, sensitivity="private"
    )
    job = claim_next_llm_job(db)
    assert job is not None

    completed = complete_llm_job(db, job, error="ollama unreachable")

    assert completed.status == "failed"
    assert completed.error == "ollama unreachable"
    assert completed.result is None


def test_registering_the_same_purpose_twice_fails_fast() -> None:
    with pytest.raises(ValueError, match="already registered"):

        @register_llm_job_handler("_test_duplicate_purpose")
        def _first(_session: Session, _job: LlmJob) -> None:
            pass

        @register_llm_job_handler("_test_duplicate_purpose")
        def _second(_session: Session, _job: LlmJob) -> None:
            pass


def test_an_unregistered_purpose_has_no_handler() -> None:
    assert get_llm_job_handler("_test_nothing_registered_this") is None
    assert get_llm_job_handler(None) is None


def test_completing_a_job_calls_its_purpose_handler(db: Session) -> None:
    seen: list[LlmJob] = []

    @register_llm_job_handler("_test_cover_letter_like")
    def _apply(_session: Session, job: LlmJob) -> None:
        seen.append(job)

    agent = create_test_agent(db)
    run = _start_run(db, agent)
    job = enqueue_llm_job(
        db,
        agent,
        run,
        "prompt",
        _Diagnosis,
        purpose="_test_cover_letter_like",
        context={"application_id": "abc"},
    )

    complete_llm_job(db, job, result={"action": "pause"})

    assert len(seen) == 1
    assert seen[0].context == {"application_id": "abc"}


def test_check_local_worker_health_is_online_with_an_empty_queue(db: Session) -> None:
    health = check_local_worker_health(db)

    assert health.offline is False
    assert health.pending_since is None


def test_check_local_worker_health_is_online_while_under_the_threshold(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)

    health = check_local_worker_health(db)

    assert health.offline is False
    assert health.pending_since is not None


def test_check_local_worker_health_is_offline_past_the_threshold(db: Session) -> None:
    # Past the default 18h (LOCAL_WORKER_OFFLINE_HOURS) — not the old 7h,
    # which is well under it.
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    job = enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    job.created_at = get_datetime_utc() - timedelta(hours=19)
    db.add(job)
    db.commit()

    health = check_local_worker_health(db)

    assert health.offline is True
    assert health.pending_since == job.created_at
    assert health.kind == "llm_job"
    assert health.item_id == job.id

    # `db` is session-scoped (tests/conftest.py): leaving this "pending"
    # and backdated would make it look like the worker is offline in any
    # later test in the whole suite that checks local worker health.
    complete_llm_job(db, job, result={"action": "pause"})


def test_check_local_worker_health_ignores_a_stuck_claimed_job(db: Session) -> None:
    # A job stuck "claimed" is reclaim_stale_llm_jobs's own, much shorter
    # lease's concern — not a sign the worker never showed up at all.
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    job = enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    job.created_at = get_datetime_utc() - timedelta(hours=7)
    job.status = "claimed"
    job.claimed_at = get_datetime_utc()
    db.add(job)
    db.commit()

    health = check_local_worker_health(db)

    assert health.offline is False
    assert health.pending_since is None


def test_check_local_worker_health_respects_a_custom_threshold(db: Session) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    job = enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    job.created_at = get_datetime_utc() - timedelta(hours=1)
    db.add(job)
    db.commit()

    health = check_local_worker_health(db, threshold=timedelta(minutes=30))

    assert health.offline is True

    complete_llm_job(db, job, result={"action": "pause"})


def _approved_draft(db: Session, *, approved_at: datetime) -> MailMessage:
    message = MailMessage(
        provider_message_id=f"<{uuid4()}@example.com>",
        sender="a@example.com",
        received_at=approved_at,
        category="important",
        confidence=0.9,
        summary="x",
        llm_status="not_needed",
        draft_status="approved",
        draft_body="Old text",
        draft_approved_at=approved_at,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def test_check_local_worker_health_is_offline_from_an_unsaved_pat_draft(
    db: Session,
) -> None:
    message = _approved_draft(db, approved_at=get_datetime_utc() - timedelta(hours=19))

    health = check_local_worker_health(db)

    assert health.offline is True
    assert health.kind == "mail_draft"
    assert health.item_id == message.id

    message.draft_status, message.draft_body = "saved", None
    db.add(message)
    db.commit()


def test_check_local_worker_health_picks_the_older_of_both_sources(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    job = enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    job.created_at = get_datetime_utc() - timedelta(hours=1)
    db.add(job)
    db.commit()
    message = _approved_draft(db, approved_at=get_datetime_utc() - timedelta(hours=19))

    health = check_local_worker_health(db)

    assert health.offline is True
    assert health.kind == "mail_draft"
    assert health.item_id == message.id

    complete_llm_job(db, job, result={"action": "pause"})
    message.draft_status, message.draft_body = "saved", None
    db.add(message)
    db.commit()


def test_count_pending_llm_jobs_counts_pending_and_claimed(db: Session) -> None:
    agent = create_test_agent(db)
    run = _start_run(db, agent)
    enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    claimed = enqueue_llm_job(db, agent, run, "prompt", _Diagnosis)
    claim_next_llm_job(db)  # claims the first pending job (FIFO)
    claimed.status = "claimed"
    db.add(claimed)
    db.commit()

    assert count_pending_llm_jobs(db) >= 1


def test_count_missed_runs_last_7_days_only_counts_worker_dependent_agents(
    db: Session,
) -> None:
    # A real "pat"/"florentino"/"mourinho" agent may already exist in this
    # session-scoped `db` (ADR 0014) from another test module, with its own
    # schedule-failure history — patching the dependent-slug set to one
    # agent this test owns outright is what makes the assertion exact
    # instead of a flaky count over shared state.
    non_worker_agent = create_test_agent(db)
    worker_agent = create_test_agent(db)
    run = AgentRun(agent_id=non_worker_agent.id, trigger="schedule", status="failed")
    db.add(run)
    db.commit()

    # Only `worker_agent`'s slug is "dependent" — `non_worker_agent`'s own
    # failure must not be counted even though it exists in the same window.
    with patch("app.agents.core.llm.WORKER_DEPENDENT_AGENT_SLUGS", {worker_agent.slug}):
        assert count_missed_runs_last_7_days(db) == 0


def test_count_missed_runs_last_7_days_counts_recent_failures_for_worker_agents(
    db: Session,
) -> None:
    worker_agent = create_test_agent(db)
    run = AgentRun(agent_id=worker_agent.id, trigger="schedule", status="failed")
    db.add(run)
    db.commit()
    db.refresh(run)

    with patch("app.agents.core.llm.WORKER_DEPENDENT_AGENT_SLUGS", {worker_agent.slug}):
        assert count_missed_runs_last_7_days(db) == 1

        run.started_at = get_datetime_utc() - timedelta(days=10)
        db.add(run)
        db.commit()

        assert count_missed_runs_last_7_days(db) == 0

    assert count_missed_runs_last_7_days(db) == 0
