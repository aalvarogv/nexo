from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlmodel import Session, select

from app.agents.core.approvals import ApprovalExecutionFailedError, decide_approval
from app.agents.core.messaging import publish_message
from app.agents.core.runner import run_agent
from app.agents.florentino.extraction import OfferRequirements
from app.agents.models import (
    Agent,
    AgentRun,
    Approval,
    CompanyNewsItem,
    JobApplication,
    JobOffer,
    ProposedAction,
)
from app.agents.providers.base import StructuredResult
from app.models import get_datetime_utc

from .conftest import live


def _decisions(db: Session, run_id: object) -> dict[str, str]:
    rows = db.exec(select(ProposedAction).where(ProposedAction.run_id == run_id)).all()
    return {a.action_type: a.decision for a in rows}


def test_florentino_is_seeded_in_dry_run_and_can_never_apply(db: Session) -> None:
    agent = db.exec(select(Agent).where(Agent.slug == "florentino")).one()

    assert agent.department is not None and agent.department.name == "Organisation"
    assert agent.department.colour == "amber"
    assert agent.mode == "dry_run"
    assert agent.autonomy["update_application_status"] == 3
    assert not any("apply" in a or "submit" in a or "send" in a for a in agent.autonomy)


def test_dry_run_scores_offers_but_stores_nothing(
    db: Session, florentino: Agent
) -> None:
    run = run_agent(db, florentino, trigger="manual")

    assert run.status == "succeeded", run.error
    assert run.output is not None and run.output["offers_new"] == 6
    assert _decisions(db, run.id)["store_offers"] == "simulated"
    assert db.exec(select(JobOffer)).all() == []


def test_requirements_extraction_is_off_until_the_owner_opts_in(
    db: Session, florentino: Agent
) -> None:
    with patch("app.agents.core.llm._hosted_provider.complete") as complete:
        run = run_agent(db, florentino, trigger="manual")

    complete.assert_not_called()
    assert run.status == "succeeded", run.error


def test_requirements_extraction_enriches_scoring_once_opted_in(
    db: Session, florentino: Agent
) -> None:
    florentino.config = {**florentino.config, "llm_requirements_enabled": True}
    db.add(florentino)
    db.commit()
    fake = StructuredResult(
        data=OfferRequirements(required_skills=["python"]),
        model="gemini-2.5-flash",
        input_tokens=1,
        output_tokens=1,
        latency_ms=1,
    )
    with patch(
        "app.agents.core.llm._hosted_provider.complete", return_value=fake
    ) as complete:
        run = run_agent(db, florentino, trigger="manual")

    assert run.status == "succeeded", run.error
    assert complete.call_count == 6  # one per fresh mock offer


def test_a_live_run_stores_scored_offers_once(db: Session, florentino: Agent) -> None:
    live(db, florentino)

    first = run_agent(db, florentino, trigger="manual")
    florentino.status = "idle"
    second = run_agent(db, florentino, trigger="manual")

    offers = db.exec(select(JobOffer)).all()
    assert len(offers) == 6
    assert first.output is not None and first.output["offers_good"] >= 1
    assert second.output is not None and second.output["offers_new"] == 0
    senior = next(o for o in offers if o.title.startswith("Senior"))
    assert senior.status == "discarded"
    assert "seniority above your profile" in senior.fit_explanation["reasons"]


def _application(db: Session, **fields: object) -> JobApplication:
    values: dict[str, object] = {
        "company": "Ruta Logística",
        "company_domain": "ruta-logistica.example",
        "role": "Data Engineer",
        "status": "applied",
        "applied_at": get_datetime_utc() - timedelta(days=2),
        **fields,
    }
    application = JobApplication(**values)  # type: ignore[arg-type]
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


def _job_mail(db: Session, sender: str, summary: str) -> None:
    pat = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    florentino = db.exec(select(Agent).where(Agent.slug == "florentino")).one()
    publish_message(
        db, pat, florentino, "job_mail", {"sender": sender, "summary": summary}
    )


def test_job_mail_becomes_a_status_update_waiting_for_approval(
    db: Session, florentino: Agent
) -> None:
    live(db, florentino)
    application = _application(db)
    _job_mail(db, "rrhh@ruta-logistica.example", "We'd like to schedule an interview")
    _job_mail(db, "rrhh@elsewhere.example", "We'd like to schedule an interview")

    run = run_agent(db, florentino, trigger="manual")

    assert run.output is not None and run.output["status_updates_proposed"] == 1
    action = db.exec(
        select(ProposedAction).where(
            ProposedAction.run_id == run.id,
            ProposedAction.action_type == "update_application_status",
        )
    ).one()
    assert action.decision == "pending_approval"
    db.refresh(application)
    assert application.status == "applied"  # nothing changes before approval

    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == action.id)
    ).one()
    decide_approval(
        db,
        approval,
        action,
        florentino,
        db.get(AgentRun, run.id),
        decision="approved",  # type: ignore[arg-type]
    )

    db.refresh(application)
    assert application.status == "interview"
    assert application.last_contact_at is not None


def test_an_approval_fails_if_the_owner_moved_the_application_meanwhile(
    db: Session, florentino: Agent
) -> None:
    live(db, florentino)
    application = _application(db)
    _job_mail(db, "rrhh@ruta-logistica.example", "Next step: interview")
    run = run_agent(db, florentino, trigger="manual")
    action = db.exec(
        select(ProposedAction).where(
            ProposedAction.run_id == run.id,
            ProposedAction.action_type == "update_application_status",
        )
    ).one()
    application.status = "rejected"
    db.add(application)
    db.commit()

    approval = db.exec(
        select(Approval).where(Approval.proposed_action_id == action.id)
    ).one()
    with pytest.raises(ApprovalExecutionFailedError, match="already 'rejected'"):
        decide_approval(
            db,
            approval,
            action,
            florentino,
            db.get(AgentRun, run.id),  # type: ignore[arg-type]
            decision="approved",
        )

    db.refresh(approval)
    assert approval.status == "failed"
    db.refresh(application)
    assert application.status == "rejected"


def test_news_and_reminders_for_applications_in_progress(
    db: Session, florentino: Agent
) -> None:
    live(db, florentino)
    _application(db, applied_at=get_datetime_utc() - timedelta(days=9))

    run = run_agent(db, florentino, trigger="manual")

    assert run.output is not None and run.output["reminders"] == 1
    categories = {n.category for n in db.exec(select(CompanyNewsItem)).all()}
    # The mock's "Ruta del vino" travel article is not about the company.
    assert categories == {"funding", "contract"}
    assert _decisions(db, run.id)["notify_follow_up"] == "executed"


def test_pat_hands_job_mail_over_with_reduced_fields_only(
    db: Session, florentino: Agent
) -> None:
    from sqlmodel import delete

    from app.agents.core.messaging import fetch_unconsumed_messages
    from app.agents.models import MailMessage

    pat = db.exec(select(Agent).where(Agent.slug == "pat")).one()
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    pat.status, pat.mode = "idle", "live"
    db.add(pat)
    db.commit()
    try:
        run = run_agent(db, pat, trigger="manual")
    finally:
        pat.mode = "dry_run"
        db.add(pat)
        db.commit()

    messages = fetch_unconsumed_messages(db, florentino, "job_mail")
    assert run.output is not None
    assert run.output["job_mail_handed_over"] == len(messages) >= 1
    assert set(messages[0].payload) == {
        "mail_message_id",
        "sender",
        "summary",
        "received_at",
    }
