"""Florentino (Organisation): job-application tracker.

See docs/agents/florentino.md. One run: collect offers → dedupe → filter
and score (deterministic) → store → notify the shortlist; then turn Pat's
job mail into proposed status updates (level 3), refresh company news for
the applications in progress, and send follow-up reminders.

Florentino never applies, never sends and never edits an application on
its own: status changes always wait for the owner.
"""

from functools import partial

from sqlmodel import Session

from app.agents.core.messaging import fetch_unconsumed_messages, mark_consumed
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.florentino import status as status_rules
from app.agents.florentino.extraction import extract_requirements
from app.agents.florentino.matching import Profile
from app.agents.florentino.news import (
    NewsSourceError,
    build_points,
    configured_news_source,
)
from app.agents.florentino.sources import (
    OfferSource,
    OfferSourceError,
    RawOffer,
    configured_offer_sources,
)
from app.agents.florentino.store import (
    active_applications,
    cv_text,
    needs_follow_up,
    new_offers,
    replace_company_news,
    score_offer,
    store_offers,
)
from app.agents.models import Agent, AgentRun, JobOffer
from app.models import get_datetime_utc

FETCH_OFFERS = "fetch_offers"
STORE_OFFERS = "store_offers"
NOTIFY_OFFERS = "notify_offers"
FETCH_COMPANY_NEWS = "fetch_company_news"
STORE_COMPANY_NEWS = "store_company_news"
UPDATE_APPLICATION_STATUS = "update_application_status"
NOTIFY_FOLLOW_UP = "notify_follow_up"

JOB_MAIL_EVENT = "job_mail"
MAX_STATUS_PROPOSALS_PER_RUN = 20
# Each company is one request to the news source; a run never does more.
MAX_NEWS_COMPANIES_PER_RUN = 5
# Each one is a call to the hosted provider (ADR 0010's free tier); a run
# never does more. Offers past this cap still get scored, just without it.
MAX_EXTRACTIONS_PER_RUN = 20


def offer_sources(profile: Profile) -> list[OfferSource]:
    return configured_offer_sources(profile.roles[:3])


def _collect(
    step_logger: StepLogger, agent: Agent, run: AgentRun, profile: Profile
) -> list[RawOffer]:
    session = step_logger.session
    with step_logger.step("Collect offers") as step:
        sources = offer_sources(profile)
        names = ", ".join(s.name for s in sources)
        gate = propose_action(
            session, agent, run, FETCH_OFFERS, f"Read job offers from: {names}"
        )

        def fetch() -> tuple[list[RawOffer], list[str]]:
            offers: list[RawOffer] = []
            failed: list[str] = []
            for source in sources:
                try:
                    offers.extend(source.fetch())
                except OfferSourceError as error:
                    failed.append(str(error))
            if failed and len(failed) == len(sources):
                # Every source failing is a failed step, never "no offers".
                raise OfferSourceError("; ".join(failed))
            return offers, failed

        result = gate.execute(fetch)
        offers, failed = result if result is not None else ([], [])
        step.detail = f"{len(offers)} offer(s) from {names}" + (
            f"; failed: {'; '.join(failed)}" if failed else ""
        )
        return offers


def _job_mail_updates(
    session: Session, step_logger: StepLogger, agent: Agent, run: AgentRun
) -> int:
    proposed = 0
    with step_logger.step("Read job mail from Pat") as step:
        messages = fetch_unconsumed_messages(session, agent, JOB_MAIL_EVENT)
        applications = active_applications(session)
        unmatched = 0
        for message in messages:
            payload = message.payload or {}
            sender = str(payload.get("sender", ""))
            summary = str(payload.get("summary", ""))
            new_status = status_rules.infer_status(summary)
            match = next(
                (
                    a
                    for a in applications
                    if status_rules.domain_matches(sender, a.company_domain)
                ),
                None,
            )
            if match is None or new_status is None:
                unmatched += 1
            elif proposed >= MAX_STATUS_PROPOSALS_PER_RUN:
                unmatched += 1
            elif status_rules.is_forward_move(match.status, new_status):
                propose_action(
                    session,
                    agent,
                    run,
                    UPDATE_APPLICATION_STATUS,
                    # The sender is shown so the owner can spot a spoofed From.
                    f"Mark {match.role} at {match.company} as {new_status} "
                    f"(mail from {sender[:120]})",
                    payload={"application_id": str(match.id), "status": new_status},
                )
                proposed += 1
            mark_consumed(session, message)
        step.detail = (
            f"{len(messages)} job mail(s): {proposed} status update(s) proposed"
            + (f", {unmatched} not matched to an application" if unmatched else "")
        )
    return proposed


def _refresh_news(
    session: Session,
    step_logger: StepLogger,
    agent: Agent,
    run: AgentRun,
    profile: Profile,
) -> int:
    stored = 0
    with step_logger.step("Refresh company news") as step:
        applications = active_applications(session)[:MAX_NEWS_COMPANIES_PER_RUN]
        if not applications:
            step.detail = "No applications in progress"
            return 0
        source = configured_news_source()
        now = get_datetime_utc()
        found: dict[str, int] = {}
        for application in applications:
            offer = (
                session.get(JobOffer, application.offer_id)
                if application.offer_id
                else None
            )
            # City and sector words that make a one-word company name count.
            context = [
                c
                for c in [
                    offer.location if offer else None,
                    *application.role.split(),
                    *profile.keywords,
                ]
                if c and len(c) > 3
            ]
            gate = propose_action(
                session,
                agent,
                run,
                FETCH_COMPANY_NEWS,
                f"Search recent news about {application.company}",
            )
            try:
                articles = (
                    gate.execute(partial(source.search, application.company)) or []
                )
            except NewsSourceError as error:
                found[application.company] = -1
                step.detail = str(error)
                continue
            points = build_points(
                articles,
                application.company,
                domain=application.company_domain,
                context=context,
                now=now,
            )
            store_gate = propose_action(
                session,
                agent,
                run,
                STORE_COMPANY_NEWS,
                f"Store {len(points)} news point(s) about {application.company}",
            )
            store_gate.execute(
                partial(replace_company_news, session, application.company, points)
            )
            found[application.company] = len(points)
            stored += len(points)
        step.detail = "; ".join(
            f"{company}: {'failed' if n < 0 else n}" for company, n in found.items()
        )
    return stored


# Private: the CV is part of what it works with (ADR 0016); offers alone
# would be public, but sensitivity is per agent.
@register_agent("florentino", data_sensitivity="private")
def run_florentino(
    step_logger: StepLogger, agent: Agent, run: AgentRun
) -> AgentRunResult:
    session = step_logger.session
    profile = Profile.from_config(agent.config)

    offers = _collect(step_logger, agent, run, profile)

    with step_logger.step("Filter and score") as step:
        fresh = new_offers(session, offers)
        cv = cv_text(session)
        # Like Centinela's own LLM step: off until the owner opts in
        # (config["llm_requirements_enabled"]), so a fresh or dry-run
        # Florentino never calls the hosted provider on its own.
        enrich = bool(agent.config.get("llm_requirements_enabled"))
        enriched = 0
        scored = []
        for index, offer in enumerate(fresh):
            extracted = None
            if enrich and index < MAX_EXTRACTIONS_PER_RUN:
                extracted = extract_requirements(
                    session,
                    agent,
                    run,
                    title=offer.title,
                    description=offer.description,
                )
                enriched += extracted is not None
            scored.append((offer, score_offer(offer, profile, cv, extracted)))
        passing = [(o, m) for o, m in scored if m.passes]
        step.detail = (
            f"{len(fresh)} new, {len(passing)} pass your filters"
            + (f", {enriched} enriched with extracted requirements" if enrich else "")
            + ("" if cv else " (no CV uploaded: scored on your profile only)")
        )

    stored = 0
    with step_logger.step("Store offers") as step:
        gate = propose_action(
            session,
            agent,
            run,
            STORE_OFFERS,
            f"Store {len(scored)} new offer(s), {len(passing)} passing your filters",
        )
        rows = gate.execute(lambda: store_offers(session, scored)) or []
        stored = len(rows)
        step.detail = f"Stored {stored}"

    good = [m for _o, m in passing if m.score >= profile.min_score]
    if good:
        with step_logger.step("Notify shortlist") as step:
            gate = propose_action(
                session,
                agent,
                run,
                NOTIFY_OFFERS,
                f"{len(good)} new offer(s) scoring {profile.min_score} or more",
            )
            gate.execute(lambda: None)
            step.detail = f"{len(good)} offer(s) at or above {profile.min_score}"

    updates = _job_mail_updates(session, step_logger, agent, run)
    news = _refresh_news(session, step_logger, agent, run, profile)

    reminders: list[str] = []
    with step_logger.step("Follow-up reminders") as step:
        now = get_datetime_utc()
        reminders = [
            reason
            for application in active_applications(session)
            if (reason := needs_follow_up(application, now))
        ]
        if reminders:
            gate = propose_action(
                session, agent, run, NOTIFY_FOLLOW_UP, "; ".join(reminders)[:500]
            )
            gate.execute(lambda: None)
        step.detail = f"{len(reminders)} reminder(s)"

    return AgentRunResult(
        summary=(
            f"{len(fresh)} new offer(s), {len(good)} shortlisted; "
            f"{updates} status update(s) proposed; {len(reminders)} reminder(s)"
        ),
        output={
            "offers_new": len(fresh),
            "offers_stored": stored,
            "offers_good": len(good),
            "status_updates_proposed": updates,
            "news_points": news,
            "reminders": len(reminders),
        },
    )
