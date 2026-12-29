import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import ColumnElement
from sqlmodel import col, func, select

from app.agents.models import MailMessage
from app.api.deps import CurrentUser, SessionDep
from app.crud import create_task as crud_create_task
from app.models import (
    Message,
    Task,
    TaskCreate,
    TaskPublic,
    TasksPublic,
    TaskUpdate,
    get_datetime_utc,
    validate_task_due_time,
    validate_task_life_area,
    validate_task_priority,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])

# What an "apply to all future" edit propagates to sibling instances of the
# same recurrence — never due_date or is_completed/completed_at, which stay
# per-instance (app.models.TaskUpdate.apply_to).
FUTURE_PROPAGATABLE_FIELDS = {"title", "description", "due_time", "duration_minutes"}


@router.get("/", response_model=TasksPublic)
def read_tasks(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    source_mail_id: uuid.UUID | None = None,
) -> Any:
    """
    Retrieve tasks, soonest due date first (tasks without a due date last).

    `source_mail_id` narrows to the task(s) created from one mail message —
    one per extracted item the owner added to Plan, so usually zero or one
    but possibly more. Inbox's linked-task block.
    """
    order_by = (col(Task.due_date).asc().nulls_last(), col(Task.created_at).desc())
    filters: list[ColumnElement[bool]] = (
        [] if current_user.is_superuser else [col(Task.owner_id) == current_user.id]
    )
    if source_mail_id is not None:
        filters.append(col(Task.source_mail_id) == source_mail_id)

    count_statement = select(func.count()).select_from(Task).where(*filters)
    count = session.exec(count_statement).one()
    statement = (
        select(Task).where(*filters).order_by(*order_by).offset(skip).limit(limit)
    )
    tasks = session.exec(statement).all()

    tasks_public = [TaskPublic.model_validate(task) for task in tasks]
    return TasksPublic(data=tasks_public, count=count)


@router.get("/{id}", response_model=TaskPublic)
def read_task(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get task by ID.
    """
    task = session.get(Task, id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not current_user.is_superuser and (task.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return task


@router.post("/", response_model=TaskPublic)
def create_task(
    *, session: SessionDep, current_user: CurrentUser, task_in: TaskCreate
) -> Any:
    """
    Create new task.
    """
    try:
        return crud_create_task(
            session=session, task_in=task_in, owner_id=current_user.id
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.put("/{id}", response_model=TaskPublic)
def update_task(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    task_in: TaskUpdate,
) -> Any:
    """
    Update a task.
    """
    task = session.get(Task, id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not current_user.is_superuser and (task.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    update_dict = task_in.model_dump(exclude_unset=True)
    apply_to_future = update_dict.pop("apply_to", "this") == "future"
    effective_due_date = update_dict.get("due_date", task.due_date)
    effective_due_time = update_dict.get("due_time", task.due_time)
    try:
        validate_task_due_time(effective_due_date, effective_due_time)
        if "priority" in update_dict:
            validate_task_priority(update_dict["priority"])
        if "life_area" in update_dict:
            validate_task_life_area(update_dict["life_area"])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    if (
        "is_completed" in update_dict
        and update_dict["is_completed"] != task.is_completed
    ):
        update_dict["completed_at"] = (
            get_datetime_utc() if update_dict["is_completed"] else None
        )
        # Completing a task created from an email ("Add to Plan") marks that
        # email's thread handled, once — never un-marked by re-opening the
        # task, same "resolved once" rule as the extracted item itself
        # (app.agents.pat.store.resolve_extracted_item).
        if update_dict["is_completed"] and task.source_mail_id is not None:
            mail = session.get(MailMessage, task.source_mail_id)
            if mail is not None and mail.handled_at is None:
                mail.handled_at = get_datetime_utc()
                session.add(mail)

    if apply_to_future and task.recurrence_id is not None and task.due_date is not None:
        future_fields = {
            key: value
            for key, value in update_dict.items()
            if key in FUTURE_PROPAGATABLE_FIELDS
        }
        if future_fields:
            siblings = session.exec(
                select(Task)
                .where(Task.recurrence_id == task.recurrence_id)
                .where(col(Task.due_date) >= task.due_date)
                .where(Task.id != task.id)
            ).all()
            for sibling in siblings:
                sibling.sqlmodel_update(future_fields)
                session.add(sibling)

    task.sqlmodel_update(update_dict)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


@router.delete("/{id}")
def delete_task(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Delete a task.
    """
    task = session.get(Task, id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not current_user.is_superuser and (task.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    session.delete(task)
    session.commit()
    return Message(message="Task deleted successfully")
