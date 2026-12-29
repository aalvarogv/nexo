import uuid
from typing import Any

from sqlmodel import Session, select

from app.core.security import get_password_hash, verify_password
from app.models import (
    Task,
    TaskCreate,
    TaskRecurrence,
    User,
    UserCreate,
    UserUpdate,
    validate_task_due_time,
    validate_task_life_area,
    validate_task_priority,
    validate_task_recurrence,
)
from app.tasks.recurrence import MAX_INSTANCES, recurrence_dates


def create_user(*, session: Session, user_create: UserCreate) -> User:
    db_obj = User.model_validate(
        user_create, update={"hashed_password": get_password_hash(user_create.password)}
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    session_user = session.exec(statement).first()
    return session_user


# Dummy hash to use for timing attack prevention when user is not found
# This is an Argon2 hash of a random password, used to ensure constant-time comparison
DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        # Prevent timing attacks by running password verification even when user doesn't exist
        # This ensures the response time is similar whether or not the email exists
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_password_hash = verify_password(password, db_user.hashed_password)
    if not verified:
        return None
    if updated_password_hash:
        db_user.hashed_password = updated_password_hash
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
    return db_user


def create_task(*, session: Session, task_in: TaskCreate, owner_id: uuid.UUID) -> Task:
    validate_task_due_time(task_in.due_date, task_in.due_time)
    validate_task_priority(task_in.priority)
    validate_task_life_area(task_in.life_area)
    if task_in.recurrence is not None:
        return create_recurring_tasks(
            session=session, task_in=task_in, owner_id=owner_id
        )[0]
    db_task = Task.model_validate(task_in, update={"owner_id": owner_id})
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task


def create_recurring_tasks(
    *, session: Session, task_in: TaskCreate, owner_id: uuid.UUID
) -> list[Task]:
    """One `TaskRecurrence` row plus one independent `Task` per generated
    date — each completes on its own; editing offers "this one" or "all
    future" (see the `apply_to` handling in app.api.routes.tasks)."""
    recurrence_in = task_in.recurrence
    assert recurrence_in is not None
    validate_task_recurrence(recurrence_in, task_in.due_date)
    assert task_in.due_date is not None

    dates = recurrence_dates(
        task_in.due_date,
        recurrence_in.frequency,
        recurrence_in.weekdays,
        recurrence_in.end_date,
        recurrence_in.end_count,
    )
    if recurrence_in.end_count is None and len(dates) > MAX_INSTANCES:
        raise ValueError(
            f"that end date would create more than {MAX_INSTANCES} tasks "
            "— pick a closer one, or an end count instead"
        )

    db_recurrence = TaskRecurrence.model_validate(
        recurrence_in, update={"owner_id": owner_id}
    )
    session.add(db_recurrence)
    session.flush()  # assigns db_recurrence.id without committing yet

    tasks = [
        Task(
            title=task_in.title,
            description=task_in.description,
            due_date=due_date,
            due_time=task_in.due_time,
            priority=task_in.priority,
            life_area=task_in.life_area,
            duration_minutes=task_in.duration_minutes,
            owner_id=owner_id,
            recurrence_id=db_recurrence.id,
        )
        for due_date in dates
    ]
    session.add_all(tasks)
    session.commit()
    for task in tasks:
        session.refresh(task)
    return tasks
