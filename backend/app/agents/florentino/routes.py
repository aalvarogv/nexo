"""Florentino's endpoints: offers, the applications module, the owner's
requirements profile and CV, and company briefs. Superuser only: the CV
and the application pipeline are the owner's private data."""

import uuid
from datetime import timedelta
from io import BytesIO
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlmodel import col, func, select

from app.agents.core.messaging import publish_message
from app.agents.florentino.cover_letter import request_cover_letter
from app.agents.florentino.facts import request_cv_facts
from app.agents.florentino.news import WINDOW_DAYS
from app.agents.florentino.prep import build_prep_pack
from app.agents.florentino.sources import web_url
from app.agents.florentino.store import CV_MAX_CHARS, CV_PDF_MAX_BYTES, news_for
from app.agents.models import (
    APPLICATION_STATUSES,
    Agent,
    AgentRun,
    ApplicationStatsPublic,
    CandidateDocument,
    CandidateDocumentPublic,
    CompanyBriefPublic,
    CompanyNewsItemPublic,
    JobApplication,
    JobApplicationCreate,
    JobApplicationPublic,
    JobApplicationsPublic,
    JobApplicationUpdate,
    JobOffer,
    JobOfferPublic,
    JobOffersPublic,
    JobOfferUpdate,
)
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.core.config import settings
from app.crud import create_task
from app.models import (
    Message,
    Task,
    TaskCreate,
    get_datetime_utc,
)

router = APIRouter(
    prefix="/agents/florentino",
    tags=["agents"],
    dependencies=[Depends(get_current_active_superuser)],
)

ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class RequirementsProfile(BaseModel):
    """The owner's requirements, stored in Florentino's config."""

    model_config = ConfigDict(extra="forbid")

    roles: list[ShortText] = Field(default_factory=list, max_length=20)
    locations: list[ShortText] = Field(default_factory=list, max_length=20)
    remote_ok: bool = True
    keywords: list[ShortText] = Field(default_factory=list, max_length=40)
    seniority: Literal["intern", "junior", "mid", "senior"] = "junior"
    excluded_companies: list[ShortText] = Field(default_factory=list, max_length=50)
    min_score: int = Field(default=50, ge=0, le=100)


class CvUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]
    content: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=CV_MAX_CHARS),
    ]


def _florentino(session: SessionDep) -> Agent:
    agent = session.exec(select(Agent).where(Agent.slug == "florentino")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Florentino is not configured")
    return agent


def _application(session: SessionDep, application_id: uuid.UUID) -> JobApplication:
    application = session.get(JobApplication, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


# --- Offers ---------------------------------------------------------------


@router.get("/offers", response_model=JobOffersPublic)
def read_offers(
    session: SessionDep,
    status: Literal["new", "shortlisted", "discarded", "tracked"] | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    filters = [col(JobOffer.status) == status] if status else []
    count = session.exec(
        select(func.count()).select_from(JobOffer).where(*filters)
    ).one()
    rows = session.exec(
        select(JobOffer)
        .where(*filters)
        .order_by(col(JobOffer.fit_score).desc(), col(JobOffer.created_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return JobOffersPublic(
        data=[JobOfferPublic.model_validate(r) for r in rows], count=count
    )


@router.patch("/offers/{offer_id}", response_model=JobOfferPublic)
def update_offer(session: SessionDep, offer_id: uuid.UUID, body: JobOfferUpdate) -> Any:
    offer = session.get(JobOffer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    if offer.status == "tracked":
        raise HTTPException(
            status_code=409, detail="This offer already has an application"
        )
    offer.status = body.status
    session.add(offer)
    session.commit()
    session.refresh(offer)
    return offer


@router.post("/offers/{offer_id}/track", response_model=JobApplicationPublic)
def track_offer(session: SessionDep, offer_id: uuid.UUID) -> Any:
    """Creates an application (status "saved") from an offer, with its
    preparation pack. Nothing is submitted anywhere."""
    offer = session.get(JobOffer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    if offer.status == "tracked":
        raise HTTPException(
            status_code=409, detail="This offer already has an application"
        )
    application = JobApplication(
        offer_id=offer.id,
        company=offer.company,
        company_domain=offer.company_domain,
        role=offer.title,
        link=web_url(offer.url),
    )
    application.prep_pack = _prep_pack(session, application, offer)
    offer.status = "tracked"
    session.add(offer)
    session.add(application)
    session.commit()
    session.refresh(application)
    return application


# --- Applications ---------------------------------------------------------


def _prep_pack(
    session: SessionDep, application: JobApplication, offer: JobOffer | None
) -> dict[str, Any]:
    explanation = offer.fit_explanation if offer else {}
    matched = [m for m in explanation.get("matched", []) if isinstance(m, str)]
    missing = [m for m in explanation.get("missing", []) if isinstance(m, str)]
    pack = build_prep_pack(
        role=application.role,
        company=application.company,
        link=application.link,
        matched=matched,
        missing=missing,
        news_points=[n.point for n in news_for(session, application.company)],
    )
    document = session.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).first()
    facts = (
        (document.facts or {}).get("facts", []) if document and document.facts else []
    )
    if facts:
        agent = _florentino(session)
        run = AgentRun(agent_id=agent.id, trigger="manual", status="succeeded")
        session.add(run)
        session.commit()
        session.refresh(run)
        request_cover_letter(
            session,
            agent,
            run,
            application_id=application.id,
            role=application.role,
            company=application.company,
            facts=facts,
            matched=matched,
            missing=missing,
        )
        pack["cover_letter_status"] = "pending"
    return pack


@router.get("/applications/stats", response_model=ApplicationStatsPublic)
def application_stats(session: SessionDep) -> Any:
    rows = session.exec(
        select(JobApplication.status, func.count()).group_by(col(JobApplication.status))
    ).all()
    by_status = dict.fromkeys(APPLICATION_STATUSES, 0)
    for status, count in rows:
        by_status[status] = count
    sent = sum(n for s, n in by_status.items() if s != "saved")
    answered = by_status["interview"] + by_status["offer"] + by_status["rejected"]
    return ApplicationStatsPublic(
        total=sum(by_status.values()),
        by_status=by_status,
        response_rate=round(answered / sent, 3) if sent else None,
    )


@router.get("/applications", response_model=JobApplicationsPublic)
def read_applications(
    session: SessionDep,
    status: Literal["saved", "applied", "interview", "offer", "rejected", "ghosted"]
    | None = None,
    company: Annotated[str | None, Query(max_length=100)] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> Any:
    filters = []
    if status:
        filters.append(col(JobApplication.status) == status)
    if company:
        filters.append(col(JobApplication.company).icontains(company))
    count = session.exec(
        select(func.count()).select_from(JobApplication).where(*filters)
    ).one()
    rows = session.exec(
        select(JobApplication)
        .where(*filters)
        .order_by(col(JobApplication.updated_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return JobApplicationsPublic(
        data=[JobApplicationPublic.model_validate(r) for r in rows], count=count
    )


@router.post("/applications", response_model=JobApplicationPublic)
def create_application(session: SessionDep, body: JobApplicationCreate) -> Any:
    offer = None
    if body.offer_id is not None:
        offer = session.get(JobOffer, body.offer_id)
        if offer is None:
            raise HTTPException(status_code=404, detail="Offer not found")
    application = JobApplication.model_validate(body)
    application.prep_pack = _prep_pack(session, application, offer)
    session.add(application)
    session.commit()
    session.refresh(application)
    return application


@router.get("/applications/{application_id}", response_model=JobApplicationPublic)
def read_application(session: SessionDep, application_id: uuid.UUID) -> Any:
    return _application(session, application_id)


@router.patch("/applications/{application_id}", response_model=JobApplicationPublic)
def update_application(
    session: SessionDep, application_id: uuid.UUID, body: JobApplicationUpdate
) -> Any:
    application = _application(session, application_id)
    application.sqlmodel_update(body.model_dump(exclude_unset=True))
    application.updated_at = get_datetime_utc()
    session.add(application)
    session.commit()
    session.refresh(application)
    return application


@router.delete("/applications/{application_id}", response_model=Message)
def delete_application(session: SessionDep, application_id: uuid.UUID) -> Any:
    application = _application(session, application_id)
    if application.offer_id and (offer := session.get(JobOffer, application.offer_id)):
        offer.status = "shortlisted"
        session.add(offer)
    session.delete(application)
    session.commit()
    return Message(message="Application deleted")


@router.post(
    "/applications/{application_id}/prep-pack", response_model=JobApplicationPublic
)
def refresh_prep_pack(session: SessionDep, application_id: uuid.UUID) -> Any:
    application = _application(session, application_id)
    offer = (
        session.get(JobOffer, application.offer_id) if application.offer_id else None
    )
    application.prep_pack = _prep_pack(session, application, offer)
    application.updated_at = get_datetime_utc()
    session.add(application)
    session.commit()
    session.refresh(application)
    return application


@router.post(
    "/applications/{application_id}/followup-task", response_model=JobApplicationPublic
)
def create_followup_task(
    session: SessionDep, application_id: uuid.UUID, current_user: CurrentUser
) -> Any:
    """Owner-triggered (the Work page's Pipeline shows this once
    `needs_followup` is true) rather than created by Florentino unattended —
    a personal to-do, not an external action, so it needs no approval, but
    still only happens on request, never silently in the background."""
    application = _application(session, application_id)
    existing = session.exec(
        select(Task).where(
            col(Task.source_application_id) == application_id,
            col(Task.is_completed).is_(False),
        )
    ).first()
    if existing is None:
        create_task(
            session=session,
            owner_id=current_user.id,
            task_in=TaskCreate(
                title=f"Follow up: {application.role} at {application.company}",
                priority="medium",
                life_area="work",
                due_date=get_datetime_utc().date(),
                source_application_id=application_id,
            ),
        )
    return application


@router.post(
    "/applications/{application_id}/snooze-followup",
    response_model=JobApplicationPublic,
)
def snooze_followup(session: SessionDep, application_id: uuid.UUID) -> Any:
    application = _application(session, application_id)
    application.followup_snoozed_until = get_datetime_utc() + timedelta(days=3)
    application.updated_at = get_datetime_utc()
    session.add(application)
    session.commit()
    session.refresh(application)
    return application


class FollowupDraftPublic(BaseModel):
    draft: str


@router.post(
    "/applications/{application_id}/draft-followup", response_model=FollowupDraftPublic
)
def draft_followup(session: SessionDep, application_id: uuid.UUID) -> Any:
    """A deterministic template, like the existing prep pack — not an Ollama
    job (ADR 0015's "private data, local model only" pattern is for mail
    bodies and CV text; this draft only ever uses the application's own
    role/company, which the owner already typed in). Generated on request
    only, same as Pat's "Draft a reply": it is never sent, only ever a
    starting point the owner edits and sends themselves."""
    application = _application(session, application_id)
    when = "applying" if application.status == "applied" else "our last conversation"
    draft = (
        f"Hi, I wanted to follow up on my application for the {application.role} "
        f"role at {application.company} — it's been a week since {when} and I'm "
        "still very interested. Is there any update on next steps?"
    )
    return FollowupDraftPublic(draft=draft)


@router.get("/applications/{application_id}/brief", response_model=CompanyBriefPublic)
def company_brief(session: SessionDep, application_id: uuid.UUID) -> Any:
    """Facts from the offer itself plus the news Florentino retrieved.
    No news is said plainly — never filled in."""
    application = _application(session, application_id)
    offer = (
        session.get(JobOffer, application.offer_id) if application.offer_id else None
    )
    facts = [f"Role: {application.role}"]
    if offer:
        if offer.location:
            facts.append(
                f"Location: {offer.location}"
                + (" (remote possible)" if offer.remote else "")
            )
        if offer.posted_at:
            facts.append(
                f"Offer posted {offer.posted_at.date().isoformat()} ({offer.source})"
            )
    if application.company_domain:
        facts.append(f"Website: https://{application.company_domain}")
    news = news_for(session, application.company)
    return CompanyBriefPublic(
        company=application.company,
        facts=facts,
        news=[CompanyNewsItemPublic.model_validate(n) for n in news],
        news_note=None
        if news
        else f"No relevant news found in the last {WINDOW_DAYS} days.",
        news_source=settings.FLORENTINO_NEWS_SOURCE,
    )


# --- Profile and CV -------------------------------------------------------


class SkillDemandItem(BaseModel):
    skill: str
    offers_pct: int
    # How many of `counted_offers` actually mention it — the frontend's
    # fallback for a small `counted_offers` shows this instead of
    # `offers_pct`, since "100% of offers" from a single tracked offer
    # reads as a much stronger signal than it is.
    count: int
    on_cv: bool


class SkillDemandPublic(BaseModel):
    data: list[SkillDemandItem]
    # How many offers any percentage/count above was computed from.
    counted_offers: int


MAX_SKILLS_DEMAND = 12


@router.get("/skills-demand", response_model=SkillDemandPublic)
def skills_demand(session: SessionDep) -> Any:
    """ "What the market asks for": each skill's share of offers Florentino
    is still considering (not discarded) that mention it, from the
    matched/missing lists `fit_explanation` already stores per offer
    (app.agents.florentino.matching) — a read-side aggregation, no new
    matching logic. A skill counts as "on your CV" if it was ever matched
    for any offer; extraction noise aside, once it's on the CV it stays
    there."""
    offers = session.exec(
        select(JobOffer).where(col(JobOffer.status) != "discarded")
    ).all()
    mentions: dict[str, int] = {}
    labels: dict[str, str] = {}
    on_cv: dict[str, bool] = {}
    counted_offers = 0
    for offer in offers:
        matched = offer.fit_explanation.get("matched") or []
        missing = offer.fit_explanation.get("missing") or []
        mentioned = {s.lower(): s for s in (*matched, *missing)}
        if not mentioned:
            continue
        counted_offers += 1
        matched_lower = {s.lower() for s in matched}
        for key, label in mentioned.items():
            mentions[key] = mentions.get(key, 0) + 1
            labels.setdefault(key, label)
            on_cv[key] = on_cv.get(key, False) or key in matched_lower
    if counted_offers == 0:
        return SkillDemandPublic(data=[], counted_offers=0)
    items = sorted(
        (
            SkillDemandItem(
                skill=labels[key],
                offers_pct=round(100 * count / counted_offers),
                count=count,
                on_cv=on_cv[key],
            )
            for key, count in mentions.items()
        ),
        key=lambda item: item.offers_pct,
        reverse=True,
    )
    return SkillDemandPublic(
        data=items[:MAX_SKILLS_DEMAND], counted_offers=counted_offers
    )


@router.get("/profile", response_model=RequirementsProfile)
def read_profile(session: SessionDep) -> Any:
    raw = _florentino(session).config.get("profile") or {}
    try:
        return RequirementsProfile.model_validate(raw)
    except ValueError:
        return RequirementsProfile()


@router.put("/profile", response_model=RequirementsProfile)
def update_profile(session: SessionDep, body: RequirementsProfile) -> Any:
    agent = _florentino(session)
    agent.config = {**agent.config, "profile": body.model_dump()}
    session.add(agent)
    session.commit()
    # Target roles shape Mourinho's content themes (architecture.md §13).
    mourinho = session.exec(select(Agent).where(Agent.slug == "mourinho")).first()
    if mourinho is not None:
        publish_message(session, agent, mourinho, "target_roles", {"roles": body.roles})
    return body


@router.get("/cv", response_model=CandidateDocumentPublic | None)
def read_cv(session: SessionDep) -> Any:
    document = session.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).first()
    if document is None:
        return None
    return CandidateDocumentPublic(
        filename=document.filename,
        uploaded_at=document.uploaded_at,
        characters=len(document.content),
    )


def _save_cv(session: SessionDep, filename: str, content: str) -> CandidateDocument:
    """Shared by the paste and PDF endpoints. The text is private: the CV
    facts a cover letter may cite (facts.py) go stale the moment the CV
    does, so they're cleared here and re-requested from the local worker
    — never kept from a previous, possibly different, CV."""
    document = session.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).first() or CandidateDocument(kind="cv", filename=filename, content="")
    document.filename = filename
    document.content = content
    document.facts = None
    document.uploaded_at = get_datetime_utc()
    session.add(document)
    session.commit()
    session.refresh(document)

    agent = _florentino(session)
    run = AgentRun(agent_id=agent.id, trigger="manual", status="succeeded")
    session.add(run)
    session.commit()
    session.refresh(run)
    request_cv_facts(session, agent, run, content)
    return document


@router.put("/cv", response_model=CandidateDocumentPublic)
def upload_cv(session: SessionDep, body: CvUpload) -> Any:
    """Plain text only (paste it, or a .txt/.md file read in the browser).
    Replaces the previous CV; the text is never returned by the API."""
    document = _save_cv(session, body.filename, body.content)
    return CandidateDocumentPublic(
        filename=document.filename,
        uploaded_at=document.uploaded_at,
        characters=len(document.content),
    )


@router.put("/cv/pdf", response_model=CandidateDocumentPublic)
def upload_cv_pdf(session: SessionDep, file: UploadFile) -> Any:
    """A PDF CV: text extracted locally with `pypdf`, never sent to any
    third-party service to parse. Same storage and retention as the
    plain-text path; a scanned, image-only PDF has no text layer to
    extract and is rejected rather than stored empty."""
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=422, detail="Only a PDF file is accepted")
    raw = file.file.read(CV_PDF_MAX_BYTES + 1)
    if len(raw) > CV_PDF_MAX_BYTES:
        raise HTTPException(
            status_code=422, detail=f"PDF too large (max {CV_PDF_MAX_BYTES // 1024} KB)"
        )
    try:
        reader = PdfReader(BytesIO(raw))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError as error:
        raise HTTPException(status_code=422, detail="Couldn't read this PDF") from error
    text = text.strip()[:CV_MAX_CHARS]
    if not text:
        raise HTTPException(
            status_code=422,
            detail="Couldn't extract text from this PDF (is it a scanned image?)",
        )
    document = _save_cv(session, file.filename or "cv.pdf", text)
    return CandidateDocumentPublic(
        filename=document.filename,
        uploaded_at=document.uploaded_at,
        characters=len(document.content),
    )


@router.delete("/cv", response_model=Message)
def delete_cv(session: SessionDep) -> Any:
    document = session.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).first()
    if document is not None:
        session.delete(document)
        session.commit()
    return Message(message="CV deleted")
