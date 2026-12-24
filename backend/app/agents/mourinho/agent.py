"""Mourinho (Business): LinkedIn content planning, drafts only.

See docs/agents/mourinho.md. Once a week it plans next week's posts from
the owner's check-in answers and the themes Florentino's target roles
suggest, drafts each one from a template (no model), and checks the draft
against the knowledge base. It never posts: no posting action exists.
"""

from datetime import date, timedelta

from sqlmodel import Session, col, select

from app.agents.core.messaging import fetch_unconsumed_messages, mark_consumed
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.models import Agent, AgentRun, CheckinAnswer, ContentSlot, PostSource
from app.agents.mourinho.llm_drafting import request_draft
from app.agents.mourinho.planning import PlannedPost, next_week_start, plan_week
from app.agents.mourinho.sources import (
    github_candidates,
    habit_candidates,
    task_candidates,
)
from app.models import get_datetime_utc

READ_INPUTS = "read_inputs"
STORE_PLAN = "store_plan"
NOTIFY_PLAN = "notify_plan"

TARGET_ROLES_EVENT = "target_roles"
ANSWER_WINDOW_DAYS = 14


def _store(
    session: Session,
    agent: Agent,
    run: AgentRun,
    week_start: date,
    posts: list[PlannedPost],
    roles: list[str] | None,
) -> int:
    if roles is not None:
        agent.config = {**agent.config, "florentino_roles": roles[:10]}
        session.add(agent)
    enrich = bool(agent.config.get("llm_drafting_enabled"))
    for post in posts:
        slot = ContentSlot(
            week_start=week_start,
            day=post.day,
            time=post.time,
            theme=post.theme,
            topic=post.topic[:255],
            format=post.format,
            source=post.source,
            source_ref=post.source_ref,
            source_text=post.source_text,
            draft=post.draft,
            status="drafted",
        )
        session.add(slot)
        session.flush()
        if post.source == "checkin" and post.source_ref is not None:
            answer = session.get(CheckinAnswer, post.source_ref)
            if answer is not None:
                answer.used_in_slot_id = slot.id
                session.add(answer)
        elif post.dedup_key is not None:
            session.add(
                PostSource(
                    source_type=post.source, source_id=post.dedup_key, slot_id=slot.id
                )
            )
        if enrich:
            request_draft(
                session,
                agent,
                run,
                slot_id=slot.id,
                format=post.format,
                source_text=post.source_text,
                themes=[post.theme] if post.theme else [],
            )
            slot.draft_status = "pending"
            session.add(slot)
    session.commit()
    return len(posts)


# Private: check-in answers are the owner's own words.
@register_agent("mourinho", data_sensitivity="private")
def run_mourinho(
    step_logger: StepLogger, agent: Agent, run: AgentRun
) -> AgentRunResult:
    session = step_logger.session
    today = get_datetime_utc().date()

    with step_logger.step("Read inputs") as step:
        propose_action(
            session,
            agent,
            run,
            READ_INPUTS,
            "Read check-in answers, tasks, habits and Florentino's target roles",
        )
        messages = fetch_unconsumed_messages(session, agent, TARGET_ROLES_EVENT)
        roles: list[str] | None = None
        if messages:
            latest = messages[-1].payload or {}
            raw = latest.get("roles", [])
            roles = (
                [r[:100] for r in raw if isinstance(r, str) and r.strip()]
                if isinstance(raw, list)
                else []
            )
        answers = session.exec(
            select(CheckinAnswer)
            .where(
                col(CheckinAnswer.used_in_slot_id).is_(None),
                CheckinAnswer.answered_on >= today - timedelta(days=ANSWER_WINDOW_DAYS),
            )
            .order_by(col(CheckinAnswer.answered_on))
        ).all()
        tasks = task_candidates(session, today)
        habits = habit_candidates(session, today)
        github_events = github_candidates(session, today)
        step.detail = (
            f"{len(answers)} unused check-in answer(s), {len(tasks)} completed task(s), "
            f"{len(habits)} habit streak(s), {len(github_events)} GitHub event(s)"
            + (
                f"; target roles from Florentino: {', '.join(roles) or 'none'}"
                if roles is not None
                else ""
            )
        )

    week_start = next_week_start(today)
    planned: list[PlannedPost] = []
    stored = 0
    with step_logger.step("Plan and draft next week") as step:
        existing = session.exec(
            select(ContentSlot).where(ContentSlot.week_start == week_start)
        ).first()
        if existing is not None:
            step.detail = f"The week of {week_start.isoformat()} is already planned"
        else:
            config = dict(agent.config)
            if roles is not None:
                config["florentino_roles"] = roles
            planned = plan_week(
                week_start,
                config,
                [(a.id, a.question_key, a.answer) for a in answers],
                task_candidates=tasks,
                habit_candidates=habits,
                github_candidates=github_events,
            )
            gate = propose_action(
                session,
                agent,
                run,
                STORE_PLAN,
                f"Plan {len(planned)} post(s) for the week of {week_start.isoformat()}",
            )
            stored = (
                gate.execute(
                    lambda: _store(session, agent, run, week_start, planned, roles)
                )
                or 0
            )
            step.detail = f"{len(planned)} post(s) planned and drafted" + (
                "" if stored else " (not stored)"
            )
        # Consumed only now: in dry-run nothing was stored, but the roles
        # are re-sent whenever the owner saves Florentino's profile.
        for message in messages:
            mark_consumed(session, message)

    if stored:
        with step_logger.step("Notify") as step:
            gate = propose_action(
                session,
                agent,
                run,
                NOTIFY_PLAN,
                f"{stored} LinkedIn draft(s) ready for the week of {week_start.isoformat()}",
            )
            gate.execute(lambda: None)
            step.detail = "Owner notified"

    return AgentRunResult(
        summary=f"{len(planned)} post(s) planned for the week of {week_start.isoformat()}",
        output={
            "week_start": week_start.isoformat(),
            "planned": len(planned),
            "stored": stored,
            "answers_used": sum(p.source == "checkin" for p in planned),
        },
    )
