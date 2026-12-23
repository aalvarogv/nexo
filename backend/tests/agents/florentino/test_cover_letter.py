from datetime import UTC, datetime

from sqlmodel import Session, select

from app.agents.core.llm import claim_next_llm_job, complete_llm_job
from app.agents.florentino.cover_letter import cited_ids, request_cover_letter
from app.agents.models import Agent, AgentRun, CandidateDocument, JobApplication


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _cv_with_facts(db: Session, *fact_ids: str) -> None:
    document = CandidateDocument(
        kind="cv",
        filename="cv.txt",
        content="...",
        facts={"facts": [{"id": i, "fact": "something"} for i in fact_ids]},
    )
    db.add(document)
    db.commit()


def _application(db: Session, **overrides: object) -> JobApplication:
    defaults: dict[str, object] = {
        "company": "Acme",
        "role": "Data Scientist",
        "status": "saved",
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    application = JobApplication.model_validate({**defaults, **overrides})
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


def test_cited_ids_reads_them_straight_from_the_text() -> None:
    assert cited_ids("Built a pipeline [F1] and led a team [F2].") == {"F1", "F2"}
    assert cited_ids("No citations here.") == set()


def test_a_well_cited_letter_replaces_the_template(
    db: Session, florentino: Agent
) -> None:
    _cv_with_facts(db, "F1", "F2")
    application = _application(db, prep_pack={"cover_letter": "[template]"})
    run = _start_run(db, florentino)
    request_cover_letter(
        db,
        florentino,
        run,
        application_id=application.id,
        role=application.role,
        company=application.company,
        facts=[{"id": "F1", "fact": "5 years of Python"}],
        matched=["python"],
        missing=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, result={"letter": "Used Python for 5 years [F1]."})

    updated = db.exec(
        select(JobApplication).where(JobApplication.id == application.id)
    ).one()
    assert updated.prep_pack is not None
    assert updated.prep_pack["cover_letter"] == "Used Python for 5 years [F1]."
    assert updated.prep_pack["cover_letter_status"] == "ready"


def test_an_unknown_citation_falls_back_to_the_template(
    db: Session, florentino: Agent
) -> None:
    _cv_with_facts(db, "F1")
    application = _application(db, prep_pack={"cover_letter": "[template]"})
    run = _start_run(db, florentino)
    request_cover_letter(
        db,
        florentino,
        run,
        application_id=application.id,
        role=application.role,
        company=application.company,
        facts=[{"id": "F1", "fact": "5 years of Python"}],
        matched=["python"],
        missing=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    # F2 doesn't exist on this CV — a hallucinated citation.
    complete_llm_job(db, job, result={"letter": "I led the F2 initiative [F2]."})

    updated = db.exec(
        select(JobApplication).where(JobApplication.id == application.id)
    ).one()
    assert updated.prep_pack is not None
    assert updated.prep_pack["cover_letter"] == "[template]"
    assert updated.prep_pack["cover_letter_status"] == "fallback"


def test_a_letter_with_no_citations_at_all_also_falls_back(
    db: Session, florentino: Agent
) -> None:
    _cv_with_facts(db, "F1")
    application = _application(db, prep_pack={"cover_letter": "[template]"})
    run = _start_run(db, florentino)
    request_cover_letter(
        db,
        florentino,
        run,
        application_id=application.id,
        role=application.role,
        company=application.company,
        facts=[{"id": "F1", "fact": "5 years of Python"}],
        matched=[],
        missing=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, result={"letter": "A generic, uncited letter."})

    updated = db.exec(
        select(JobApplication).where(JobApplication.id == application.id)
    ).one()
    assert updated.prep_pack is not None
    assert updated.prep_pack["cover_letter_status"] == "fallback"


def test_a_failed_job_falls_back_without_touching_the_template(
    db: Session, florentino: Agent
) -> None:
    _cv_with_facts(db, "F1")
    application = _application(db, prep_pack={"cover_letter": "[template]"})
    run = _start_run(db, florentino)
    request_cover_letter(
        db,
        florentino,
        run,
        application_id=application.id,
        role=application.role,
        company=application.company,
        facts=[{"id": "F1", "fact": "5 years of Python"}],
        matched=[],
        missing=[],
    )
    job = claim_next_llm_job(db)
    assert job is not None

    complete_llm_job(db, job, error="ollama unreachable")

    updated = db.exec(
        select(JobApplication).where(JobApplication.id == application.id)
    ).one()
    assert updated.prep_pack is not None
    assert updated.prep_pack["cover_letter"] == "[template]"
    assert updated.prep_pack["cover_letter_status"] == "fallback"
