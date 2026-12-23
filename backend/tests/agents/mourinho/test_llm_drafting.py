from collections.abc import Generator
from datetime import date

import pytest
from sqlmodel import Session, delete, select

from app.agents.core.llm import claim_next_llm_job, complete_llm_job
from app.agents.models import Agent, AgentRun, ContentSlot
from app.agents.mourinho.llm_drafting import DRAFT_PURPOSE, request_draft


# The `db` fixture is session-scoped: a job left pending by one test would
# otherwise leak into the next (same precedent as tests/agents/core/test_llm.py).
@pytest.fixture(autouse=True)
def _drain_pending_llm_jobs(db: Session) -> Generator[None]:
    yield
    while claim_next_llm_job(db) is not None:
        pass


def _run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _slot(db: Session, *, source_text: str = "Shipped the tracker.") -> ContentSlot:
    today = date(2027, 1, 11)
    slot = ContentSlot(
        week_start=today,
        day=today,
        time="08:30",
        topic="t",
        format="win",
        source="task",
        draft="[template draft]",
        source_text=source_text,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


def test_request_draft_queues_a_private_job_with_the_slot_in_context(
    db: Session,
) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)

    job = request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=["DataScience"],
    )

    assert job.purpose == DRAFT_PURPOSE
    assert job.context == {"slot_id": str(slot.id)}


def test_a_good_rewrite_replaces_the_template(db: Session) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)
    request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(
        db,
        job,
        result={"post": "Shipped the tracker this week. What are you building?"},
    )

    updated = db.exec(select(ContentSlot).where(ContentSlot.id == slot.id)).one()
    assert updated.draft == "Shipped the tracker this week. What are you building?"
    assert updated.draft_status == "enhanced"


def test_a_rewrite_with_an_invented_number_falls_back_to_the_template(
    db: Session,
) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)
    request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    # "10x" isn't in the source text — an invented number.
    complete_llm_job(db, job, result={"post": "Made it 10x faster!"})

    updated = db.exec(select(ContentSlot).where(ContentSlot.id == slot.id)).one()
    assert updated.draft == "[template draft]"
    assert updated.draft_status == "fallback"


def test_an_unparsable_result_falls_back_to_the_template(db: Session) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)
    request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, result={"wrong_field": "nope"})

    updated = db.exec(select(ContentSlot).where(ContentSlot.id == slot.id)).one()
    assert updated.draft == "[template draft]"
    assert updated.draft_status == "fallback"


def test_a_failed_job_falls_back_without_touching_the_template(db: Session) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)
    request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, error="model unavailable")

    updated = db.exec(select(ContentSlot).where(ContentSlot.id == slot.id)).one()
    assert updated.draft == "[template draft]"
    assert updated.draft_status == "fallback"


def test_a_job_whose_slot_was_deleted_is_a_no_op(db: Session) -> None:
    db.exec(delete(ContentSlot))  # type: ignore[call-overload]
    db.commit()
    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    run = _run(db, mourinho)
    slot = _slot(db)
    request_draft(
        db,
        mourinho,
        run,
        slot_id=slot.id,
        format="win",
        source_text=slot.source_text or "",
        themes=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None
    db.delete(slot)
    db.commit()

    complete_llm_job(db, job, result={"post": "Fine, no issues here."})
