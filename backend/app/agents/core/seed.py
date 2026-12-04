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
            # See docs/decisions/0003-meteo-scheduling.md. The scheduler
            # falls back to these same values in code, so an agent row
            # seeded before this point (e.g. the already-live database)
            # keeps working without a manual data fix.
            schedule={
                "daily_at": "09:00",
                "timezone": "Europe/Madrid",
                "cooldown_minutes": 30,
            },
            config={"stale_after_minutes": 60},
            limits={"running_timeout_minutes": 15},
        )
        session.add(meteo)
        session.commit()
