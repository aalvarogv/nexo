from datetime import datetime
from typing import Any

from sqlmodel import Session

from app.agents.models import Agent, Department
from tests.utils.utils import random_lower_string


def create_test_department(db: Session) -> Department:
    department = Department(name=random_lower_string(), colour="slate")
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


def create_test_agent(
    db: Session,
    *,
    status: str = "idle",
    mode: str = "dry_run",
    schedule: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
    autonomy: dict[str, Any] | None = None,
    limits: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> Agent:
    department = create_test_department(db)
    agent = Agent(
        department_id=department.id,
        slug=random_lower_string(),
        name=random_lower_string(),
        status=status,
        mode=mode,
        schedule=schedule,
        config=config or {},
        autonomy=autonomy or {},
        limits=limits or {},
    )
    db.add(agent)
    db.commit()
    if created_at is not None:
        # Overridden after the insert — `created_at`'s `default_factory`
        # always wins over a constructor argument otherwise (it's for
        # scheduling tests that need an agent to predate a past
        # occurrence of its own schedule, see `most_recent_due_at`).
        agent.created_at = created_at
        db.add(agent)
        db.commit()
    db.refresh(agent)
    return agent
