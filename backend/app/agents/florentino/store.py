"""Florentino's storage helpers: offers, company news, the CV."""

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlmodel import Session, col, delete, select

from app.agents.florentino.extraction import OfferRequirements
from app.agents.florentino.matching import Match, Profile, match_offer
from app.agents.florentino.news import NewsPoint, company_key
from app.agents.florentino.sources import RawOffer, web_url
from app.agents.models import (
    CandidateDocument,
    CompanyNewsItem,
    JobApplication,
    JobOffer,
)

CV_MAX_CHARS = 20_000
CV_PDF_MAX_BYTES = 5 * 1024 * 1024


def new_offers(session: Session, offers: Iterable[RawOffer]) -> list[RawOffer]:
    """Drops offers already stored (by source key) and duplicates within
    the batch."""
    batch: dict[str, RawOffer] = {}
    for offer in offers:
        batch.setdefault(offer.source_key, offer)
    if not batch:
        return []
    known = set(
        session.exec(
            select(JobOffer.source_key).where(col(JobOffer.source_key).in_(batch))
        ).all()
    )
    return [offer for key, offer in batch.items() if key not in known]


def cv_text(session: Session) -> str:
    document = session.exec(
        select(CandidateDocument).where(CandidateDocument.kind == "cv")
    ).first()
    return document.content if document else ""


def score_offer(
    offer: RawOffer,
    profile: Profile,
    cv: str,
    extracted: OfferRequirements | None = None,
) -> Match:
    return match_offer(
        title=offer.title,
        company=offer.company,
        location=offer.location,
        remote=offer.remote,
        description=offer.description,
        profile=profile,
        cv_text=cv,
        extracted=extracted,
    )


def store_offers(
    session: Session, scored: list[tuple[RawOffer, Match]]
) -> list[JobOffer]:
    rows = []
    for offer, match in scored:
        row = JobOffer(
            source_key=offer.source_key,
            source=offer.source,
            title=offer.title[:255],
            company=offer.company[:255],
            company_domain=offer.company_domain,
            location=(offer.location or "")[:255] or None,
            remote=offer.remote,
            url=web_url(offer.url),
            description=offer.description,
            posted_at=offer.posted_at,
            fit_score=match.score,
            fit_explanation=match.explanation(),
            status="new" if match.passes else "discarded",
        )
        session.add(row)
        rows.append(row)
    session.commit()
    for row in rows:
        session.refresh(row)
    return rows


def replace_company_news(
    session: Session, company: str, points: list[NewsPoint]
) -> int:
    """The brief always reflects the latest search: old points for the
    company are replaced, never accumulated past the 90-day window."""
    key = company_key(company)
    session.exec(delete(CompanyNewsItem).where(col(CompanyNewsItem.company_key) == key))
    for point in points:
        session.add(
            CompanyNewsItem(
                company_key=key,
                category=point.category,
                point=point.point,
                headline=point.headline,
                url=point.url,
                source_domain=point.source_domain,
                published_at=point.published_at,
            )
        )
    session.commit()
    return len(points)


def news_for(session: Session, company: str) -> list[CompanyNewsItem]:
    return list(
        session.exec(
            select(CompanyNewsItem)
            .where(CompanyNewsItem.company_key == company_key(company))
            .order_by(col(CompanyNewsItem.published_at).desc())
        ).all()
    )


def active_applications(session: Session) -> list[JobApplication]:
    return list(
        session.exec(
            select(JobApplication).where(
                col(JobApplication.status).in_(
                    ("saved", "applied", "interview", "offer")
                )
            )
        ).all()
    )


def needs_follow_up(application: JobApplication, now: datetime) -> str | None:
    """A reminder reason, or None: no reply 7 days after applying, or an
    interview within the next 48 hours."""
    if application.status == "applied" and application.applied_at is not None:
        last = application.last_contact_at or application.applied_at
        if (now - _aware(last)).days >= 7:
            return f"No reply from {application.company} in 7+ days — follow up?"
    if application.status == "interview" and application.interview_at is not None:
        hours = (_aware(application.interview_at) - now).total_seconds() / 3600
        if 0 <= hours <= 48:
            return f"Interview with {application.company} within 48 hours — prep pack ready"
    return None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)
