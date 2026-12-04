from sqlmodel import Session

from app.agents.models import Agent, Department
from tests.utils.utils import random_lower_string


def create_test_department(db: Session) -> Department:
    department = Department(name=random_lower_string(), colour="slate")
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


def create_test_agent(db: Session, *, status: str = "idle") -> Agent:
    department = create_test_department(db)
    agent = Agent(
        department_id=department.id,
        slug=random_lower_string(),
        name=random_lower_string(),
        status=status,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent
