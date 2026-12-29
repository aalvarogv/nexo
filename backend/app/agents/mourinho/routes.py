"""Mourinho's endpoints: the daily check-in, the content plan, reference
posts and the knowledge base. Superuser only (the owner's own words)."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import col, func, select

from app.agents.models import (
    CheckinAnswer,
    CheckinAnswerCreate,
    CheckinQuestionPublic,
    ContentPlanPublic,
    ContentSlot,
    ContentSlotPublic,
    ContentSlotUpdate,
    KnowledgeTipPublic,
    ReferencePost,
    ReferencePostCreate,
    ReferencePostPublic,
    ReferencePostsPublic,
)
from app.agents.mourinho.checkin import question_for
from app.agents.mourinho.drafting import quality_issues
from app.agents.mourinho.knowledge import TIPS
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.crud import create_task
from app.models import Message, TaskCreate, get_datetime_utc

router = APIRouter(
    prefix="/agents/mourinho",
    tags=["agents"],
    dependencies=[Depends(get_current_active_superuser)],
)

MAX_REFERENCE_POSTS = 50


def _today() -> date:
    return get_datetime_utc().date()


def _todays_answer(session: SessionDep, day: date, key: str) -> CheckinAnswer | None:
    return session.exec(
        select(CheckinAnswer).where(
            CheckinAnswer.answered_on == day, CheckinAnswer.question_key == key
        )
    ).first()


@router.get("/checkin", response_model=CheckinQuestionPublic)
def read_checkin(session: SessionDep) -> Any:
    day = _today()
    key, question = question_for(day)
    answer = _todays_answer(session, day, key)
    return CheckinQuestionPublic(
        question_key=key,
        question=question,
        day=day,
        answer=answer.answer if answer else None,
    )


@router.put("/checkin", response_model=CheckinQuestionPublic)
def answer_checkin(session: SessionDep, body: CheckinAnswerCreate) -> Any:
    day = _today()
    key, question = question_for(day)
    answer = _todays_answer(session, day, key)
    if answer is not None and answer.used_in_slot_id is not None:
        raise HTTPException(
            status_code=409, detail="This answer is already part of a planned post"
        )
    answer = answer or CheckinAnswer(
        question_key=key, question=question, answer="", answered_on=day
    )
    answer.answer = body.answer.strip()
    session.add(answer)
    session.commit()
    return CheckinQuestionPublic(
        question_key=key, question=question, day=day, answer=answer.answer
    )


def _slot_public(slot: ContentSlot) -> ContentSlotPublic:
    source_text = slot.source_text or slot.topic
    return ContentSlotPublic.model_validate(
        slot, update={"issues": quality_issues(slot.draft or "", source_text)}
    )


@router.get("/plan", response_model=ContentPlanPublic | None)
def read_plan(session: SessionDep, week_start: date | None = None) -> Any:
    """One week's plan; without `week_start`, the latest planned week."""
    if week_start is None:
        week_start = session.exec(select(func.max(ContentSlot.week_start))).one()
        if week_start is None:
            return None
    slots = session.exec(
        select(ContentSlot)
        .where(ContentSlot.week_start == week_start)
        .order_by(col(ContentSlot.day), col(ContentSlot.time))
    ).all()
    return ContentPlanPublic(
        week_start=week_start, data=[_slot_public(s) for s in slots]
    )


@router.patch("/slots/{slot_id}", response_model=ContentSlotPublic)
def update_slot(
    session: SessionDep,
    slot_id: uuid.UUID,
    body: ContentSlotUpdate,
    current_user: CurrentUser,
) -> Any:
    slot = session.get(ContentSlot, slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail="Post not found")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("status", "") is None:  # status is never cleared
        raise HTTPException(status_code=422, detail="status can't be null")
    slot.sqlmodel_update(changes)
    slot.updated_at = get_datetime_utc()
    # Approving a draft creates its "Publish" task on Plan, once — not on
    # every subsequent edit of an already-approved slot.
    if changes.get("status") == "ready" and slot.publish_task_id is None:
        task = create_task(
            session=session,
            owner_id=current_user.id,
            task_in=TaskCreate(
                title=f"Publish: {slot.topic}",
                priority="medium",
                life_area="work",
                due_date=slot.day,
            ),
        )
        slot.publish_task_id = task.id
    session.add(slot)
    session.commit()
    session.refresh(slot)
    return _slot_public(slot)


@router.get("/references", response_model=ReferencePostsPublic)
def read_references(
    session: SessionDep, limit: int = Query(default=MAX_REFERENCE_POSTS, ge=1, le=100)
) -> Any:
    rows = session.exec(
        select(ReferencePost)
        .order_by(col(ReferencePost.created_at).desc())
        .limit(limit)
    ).all()
    count = session.exec(select(func.count()).select_from(ReferencePost)).one()
    return ReferencePostsPublic(
        data=[ReferencePostPublic.model_validate(r) for r in rows], count=count
    )


@router.post("/references", response_model=ReferencePostPublic)
def create_reference(session: SessionDep, body: ReferencePostCreate) -> Any:
    count = session.exec(select(func.count()).select_from(ReferencePost)).one()
    if count >= MAX_REFERENCE_POSTS:
        raise HTTPException(
            status_code=409, detail=f"At most {MAX_REFERENCE_POSTS} reference posts"
        )
    post = ReferencePost.model_validate(body)
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


@router.delete("/references/{post_id}", response_model=Message)
def delete_reference(session: SessionDep, post_id: uuid.UUID) -> Any:
    post = session.get(ReferencePost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Reference post not found")
    session.delete(post)
    session.commit()
    return Message(message="Reference post deleted")


@router.get("/knowledge", response_model=list[KnowledgeTipPublic])
def read_knowledge() -> Any:
    return [KnowledgeTipPublic(**tip) for tip in TIPS]
