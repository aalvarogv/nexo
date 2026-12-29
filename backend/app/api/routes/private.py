import uuid
from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import select

from app.agents.core.approvals import create_approval
from app.agents.core.errors import ActionPreconditionError
from app.agents.core.executors import get_action_executor, register_action_executor
from app.agents.florentino.news import company_key
from app.agents.models import (
    Agent,
    AgentRun,
    AgentRunStep,
    CompanyNewsItem,
    ContentSlot,
    JobApplication,
    JobOffer,
    MailMessage,
    Notification,
    ProposedAction,
)
from app.agents.pat.drafts import propose_draft as propose_pat_draft
from app.agents.pat.store import Category, LlmStatus
from app.api.deps import SessionDep
from app.core.security import get_password_hash
from app.models import (
    User,
    UserPublic,
    get_datetime_utc,
)

router = APIRouter(tags=["private"], prefix="/private")


class PrivateUserCreate(BaseModel):
    email: str
    password: str
    full_name: str
    is_verified: bool = False


@router.post("/users/", response_model=UserPublic)
def create_user(user_in: PrivateUserCreate, session: SessionDep) -> Any:
    """
    Create a new user.
    """

    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
    )

    session.add(user)
    session.commit()

    return user


class PrivateAgentRunStepCreate(BaseModel):
    name: str
    status: str = "succeeded"
    detail: str | None = None


class PrivateAgentProposedActionCreate(BaseModel):
    action_type: str
    payload_summary: str | None = None
    autonomy_level: int
    decision: str
    executed: bool = True


class PrivateAgentRunCreate(BaseModel):
    output: dict[str, Any] | None = None
    trigger: str = "manual"
    status: str = "succeeded"
    error: str | None = None
    summary: str | None = None
    steps: list[PrivateAgentRunStepCreate] = []
    proposed_actions: list[PrivateAgentProposedActionCreate] = []


@router.post("/agents/{slug}/seed-run")
def seed_agent_run(
    slug: str, run_in: PrivateAgentRunCreate, session: SessionDep
) -> Any:
    """
    Seed a run — with its steps and proposed actions — so e2e tests can
    render an agent's run history without ever calling the real agent code
    (originally for Meteo's forecast, see
    docs/decisions/0002-weather-endpoint-as-temporary-bridge.md; extended
    for the Agents UI's run detail view).
    """
    agent = session.exec(select(Agent).where(Agent.slug == slug)).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    now = get_datetime_utc()
    run = AgentRun(
        agent_id=agent.id,
        trigger=run_in.trigger,
        status=run_in.status,
        finished_at=now if run_in.status != "running" else None,
        error=run_in.error,
        summary=run_in.summary,
        output=run_in.output,
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    for step_in in run_in.steps:
        session.add(
            AgentRunStep(
                run_id=run.id,
                name=step_in.name,
                status=step_in.status,
                finished_at=now if step_in.status != "running" else None,
                detail=step_in.detail,
            )
        )

    for action_in in run_in.proposed_actions:
        session.add(
            ProposedAction(
                run_id=run.id,
                action_type=action_in.action_type,
                payload_summary=action_in.payload_summary,
                autonomy_level=action_in.autonomy_level,
                decision=action_in.decision,
                executed_at=now if action_in.executed else None,
            )
        )

    session.commit()

    return {"ok": True, "run_id": str(run.id)}


class PrivateNotificationCreate(BaseModel):
    title: str
    body: str
    read: bool = False


@router.post("/agents/{slug}/seed-notification")
def seed_notification(
    slug: str, notification_in: PrivateNotificationCreate, session: SessionDep
) -> Any:
    """Seeds a delivered in-app notification (and the minimal run it has to
    reference), for e2e tests of the notification bell (see
    docs/design/ui-guidelines.md "Notification bell").
    """
    agent = session.exec(select(Agent).where(Agent.slug == slug)).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    now = get_datetime_utc()
    run = AgentRun(
        agent_id=agent.id, trigger="manual", status="succeeded", finished_at=now
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    notification = Notification(
        agent_id=agent.id,
        run_id=run.id,
        title=notification_in.title,
        body=notification_in.body,
        sent_at=now,
        read_at=now if notification_in.read else None,
    )
    session.add(notification)
    session.commit()

    return {"ok": True}


class PrivateApprovalCreate(BaseModel):
    # Only throwaway action types: the executor registry is process-global,
    # so a seed must never be able to claim a real action type's name.
    action_type: str = Field(pattern=r"^test_[a-z0-9_-]+$", max_length=100)
    payload_summary: str | None = None
    payload: dict[str, Any] | None = None
    # Negative seeds an already-expired approval (for the e2e expiry test).
    expires_in_hours: float = 24
    # Registers `SeedEditablePayload` as the action type's payload model,
    # so the e2e "edit before approving" path has a schema to edit against.
    editable: bool = False
    # Registers an executor that always raises (for the e2e "failed" path).
    executor_fails: bool = False


class SeedEditablePayload(BaseModel):
    """A stand-in payload contract covering each field kind the inbox's
    schema-driven form renders (text, bounded integer, enum, boolean) plus
    a read-only target, like a real action's target identifier.
    """

    reference: str = Field(title="Reference", json_schema_extra={"readOnly": True})
    message: str = Field(min_length=1, max_length=200, title="Message")
    priority: int = Field(ge=1, le=5, title="Priority")
    channel: Literal["in_app", "telegram"] = Field(title="Channel")
    notify: bool = Field(default=False, title="Notify")


@router.post("/agents/{slug}/seed-approval")
def seed_approval(
    slug: str, approval_in: PrivateApprovalCreate, session: SessionDep
) -> Any:
    """Seeds a pending level-3 approval for e2e tests of the approvals
    inbox, bypassing a real agent run (same bypass as `seed_agent_run`
    above). No real agent proposes a level-3 action yet (that starts with
    Pat, Block 7b), so approving one here would otherwise 500 for lack of
    a registered executor — this registers a no-op executor for the
    caller's `action_type` the first time it's seen, purely so the e2e
    "approve" path has something to run.
    """
    agent = session.exec(select(Agent).where(Agent.slug == slug)).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    if get_action_executor(approval_in.action_type) is None:

        def _seeded_executor(*_args: Any) -> None:
            if approval_in.executor_fails:
                raise ActionPreconditionError("seeded executor failure")

        register_action_executor(
            approval_in.action_type,
            payload_model=SeedEditablePayload if approval_in.editable else None,
        )(_seeded_executor)

    now = get_datetime_utc()
    run = AgentRun(
        agent_id=agent.id, trigger="manual", status="succeeded", finished_at=now
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    proposed_action = ProposedAction(
        run_id=run.id,
        action_type=approval_in.action_type,
        payload_summary=approval_in.payload_summary,
        payload=approval_in.payload,
        autonomy_level=3,
        decision="pending_approval",
    )
    session.add(proposed_action)
    session.commit()
    session.refresh(proposed_action)

    approval = create_approval(
        session,
        agent,
        run,
        proposed_action,
        expires_at=now + timedelta(hours=approval_in.expires_in_hours),
    )

    return {"ok": True, "approval_id": str(approval.id)}


class PrivateDateItem(BaseModel):
    date: str
    kind: Literal["deadline", "event", "payment_due", "mentioned"] = "mentioned"
    label: str | None = None


class PrivateMailCreate(BaseModel):
    category: Category
    sender: str = Field(default="sender@example.com", max_length=255)
    subject: str | None = Field(default=None, max_length=255)
    summary: str = Field(max_length=280)
    confidence: float = Field(default=0.9, ge=0, le=1)
    llm_status: LlmStatus = "not_needed"
    dates: list[PrivateDateItem] = Field(default_factory=list)
    tasks: list[str] = Field(default_factory=list)
    routed_to: str | None = None
    # Opens a real pending draft approval (Pat's own code path).
    draft: str | None = Field(default=None, max_length=2000)


@router.post("/agents/pat/seed-mail")
def seed_mail(mail_in: PrivateMailCreate, session: SessionDep) -> dict[str, str]:
    """Synthetic mail for e-2-e tests (development only, like the rest of
    this router). A unique id per call: tests run in parallel. `extracted`
    is built in the same shape `app.agents.pat.store.store_messages` uses
    for real mail, so the Inbox's "Add to Plan"/"Dismiss" actions work on
    seeded mail exactly as they do in production."""
    message = MailMessage(
        provider_message_id=f"<{uuid.uuid4()}@e2e.nexo>",
        sender=mail_in.sender,
        subject=mail_in.subject,
        received_at=get_datetime_utc(),
        category=mail_in.category,
        confidence=mail_in.confidence,
        summary=mail_in.summary,
        extracted={
            "dates": [
                {
                    "date": d.date,
                    "kind": d.kind,
                    "label": d.label or d.date,
                    "status": "pending",
                    "task_id": None,
                }
                for d in mail_in.dates
            ],
            "tasks": [
                {"text": t, "status": "pending", "task_id": None} for t in mail_in.tasks
            ],
        },
        llm_status=mail_in.llm_status,
        routed_to=mail_in.routed_to,
    )
    session.add(message)
    session.commit()
    if mail_in.draft is not None:
        pat = session.exec(select(Agent).where(Agent.slug == "pat")).one()
        run = AgentRun(agent_id=pat.id, trigger="manual", status="succeeded")
        session.add(run)
        session.commit()
        propose_pat_draft(session, pat, run, message, mail_in.draft)
    return {"id": str(message.id)}


class PrivateOfferCreate(BaseModel):
    title: str = Field(max_length=255)
    company: str = Field(max_length=255)
    fit_score: int = Field(default=75, ge=0, le=100)
    # Synthetic news points for the company's brief.
    news: list[Literal["layoffs", "acquisition", "funding", "contract"]] = Field(
        default_factory=list, max_length=5
    )


@router.post("/agents/florentino/seed-offer")
def seed_offer(offer_in: PrivateOfferCreate, session: SessionDep) -> dict[str, str]:
    """A synthetic offer (and optional news) for e-2-e tests. A unique id
    per call: tests run in parallel."""
    key = uuid.uuid4().hex[:12]
    offer = JobOffer(
        source_key=f"e2e:{key}",
        source="mock",
        title=offer_in.title,
        company=offer_in.company,
        company_domain=f"{key}.example",
        location="Málaga",
        url=f"https://{key}.example/jobs/1",
        description="Python and SQL.",
        fit_score=offer_in.fit_score,
        fit_explanation={"matched": ["python", "sql"], "missing": [], "reasons": []},
    )
    session.add(offer)
    now = get_datetime_utc()
    for index, category in enumerate(offer_in.news):
        session.add(
            CompanyNewsItem(
                company_key=company_key(offer_in.company),
                category=category,
                point=_E2E_NEWS_POINTS[category],
                headline=f"{offer_in.company} {category} headline",
                url=f"https://news.example/{key}/{index}",
                source_domain="news.example",
                published_at=now - timedelta(days=index + 1),
            )
        )
    session.commit()
    return {"id": str(offer.id)}


class PrivateApplicationCreate(BaseModel):
    company: str = Field(max_length=255)
    role: str = Field(max_length=255)
    status: str = Field(default="applied", max_length=20)
    # How many days ago the application went in, for testing the 7-day
    # follow-up rule without waiting for real time to pass.
    applied_days_ago: int = Field(default=0, ge=0, le=365)


@router.post("/agents/florentino/seed-application")
def seed_application(
    application_in: PrivateApplicationCreate, session: SessionDep
) -> dict[str, str]:
    """A synthetic application for e-2-e tests, optionally backdated to
    exercise the "no reply for over a week" rule."""
    applied_at = get_datetime_utc() - timedelta(days=application_in.applied_days_ago)
    application = JobApplication(
        company=application_in.company,
        role=application_in.role,
        status=application_in.status,
        applied_at=applied_at,
        last_contact_at=applied_at,
    )
    session.add(application)
    session.commit()
    return {"id": str(application.id)}


_E2E_NEWS_POINTS = {
    "layoffs": "Reported job cuts — ask how the team you'd join was affected.",
    "acquisition": "Involved in an acquisition or merger.",
    "funding": "Raised new funding — a sign of growth plans you can ask about.",
    "contract": "Announced a new contract or partnership.",
}


class PrivateSlotCreate(BaseModel):
    draft: str = Field(max_length=3000)
    topic: str = Field(default="Seeded topic", max_length=255)


@router.post("/agents/mourinho/seed-slot")
def seed_slot(slot_in: PrivateSlotCreate, session: SessionDep) -> dict[str, str]:
    """A planned post in a far-future week, so it is the latest plan."""
    week = date(2099, 1, 5)
    slot = ContentSlot(
        week_start=week,
        day=week + timedelta(days=1),
        time="08:30",
        topic=slot_in.topic,
        format="lesson",
        source="idea",
        draft=slot_in.draft,
        status="drafted",
    )
    session.add(slot)
    session.commit()
    return {"id": str(slot.id)}
