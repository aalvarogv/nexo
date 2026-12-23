from sqlmodel import Session, select

from app.agents.core.llm import claim_next_llm_job, complete_llm_job
from app.agents.florentino.facts import request_cv_facts
from app.agents.models import Agent, AgentRun, CandidateDocument


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _cv(db: Session) -> CandidateDocument:
    document = CandidateDocument(kind="cv", filename="cv.txt", content="...")
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def test_a_valid_result_is_cached_on_the_cv(db: Session, florentino: Agent) -> None:
    _cv(db)
    run = _start_run(db, florentino)
    request_cv_facts(db, florentino, run, "my cv text")
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(
        db, job, result={"facts": [{"id": "F1", "fact": "5 years of Python"}]}
    )

    document = db.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).one()
    assert document.facts == {"facts": [{"id": "F1", "fact": "5 years of Python"}]}


def test_a_result_that_does_not_validate_leaves_facts_unset(
    db: Session, florentino: Agent
) -> None:
    _cv(db)
    run = _start_run(db, florentino)
    request_cv_facts(db, florentino, run, "my cv text")
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, result={"facts": "not a list"})

    document = db.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).one()
    assert document.facts is None


def test_a_failed_job_leaves_facts_unset(db: Session, florentino: Agent) -> None:
    _cv(db)
    run = _start_run(db, florentino)
    request_cv_facts(db, florentino, run, "my cv text")
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, error="ollama unreachable")

    document = db.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).one()
    assert document.facts is None


def test_no_cv_row_is_a_no_op_not_a_crash(db: Session, florentino: Agent) -> None:
    run = _start_run(db, florentino)
    request_cv_facts(db, florentino, run, "my cv text")
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, result={"facts": []})  # does not raise
