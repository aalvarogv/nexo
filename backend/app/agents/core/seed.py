from sqlmodel import Session, select

from app.agents.models import Agent, Department

# Built-in agents are code, not owner data: this seeds the department and
# agent rows they need to exist, idempotently, alongside the first
# superuser (see app.core.db.init_db).


def seed_builtin_agents(session: Session) -> None:
    department = session.exec(
        select(Department).where(Department.name == "Environment")
    ).first()
    if not department:
        department = Department(name="Environment", colour="slate")
        session.add(department)
        session.commit()
        session.refresh(department)

    meteo = session.exec(select(Agent).where(Agent.slug == "meteo")).first()
    if not meteo:
        meteo = Agent(
            department_id=department.id,
            slug="meteo",
            name="Meteo",
            description=(
                "Fetches the weather forecast for today and the next two days."
            ),
        )
        session.add(meteo)
        session.commit()
