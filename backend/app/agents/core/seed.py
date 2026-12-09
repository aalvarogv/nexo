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
            # See docs/agents/meteo.md "Actions and autonomy". Meteo has
            # always fetched and stored real data in practice (both actions
            # are "silent" by design, see architecture.md §4) — `mode="live"`
            # just makes that explicit now that the rules engine enforces it.
            mode="live",
            autonomy={"fetch_forecast": 0, "store_forecast_snapshot": 1},
            limits={"running_timeout_minutes": 15},
        )
        session.add(meteo)
        session.commit()

    system_department = session.exec(
        select(Department).where(Department.name == "System")
    ).first()
    if not system_department:
        system_department = Department(name="System", colour="grey")
        session.add(system_department)
        session.commit()
        session.refresh(system_department)

    centinela = session.exec(select(Agent).where(Agent.slug == "centinela")).first()
    if not centinela:
        centinela = Agent(
            department_id=system_department.id,
            slug="centinela",
            name="Centinela",
            description=(
                "Watches every scheduled agent and flags the ones that have gone quiet."
            ),
            schedule={
                "daily_at": "09:30",
                "timezone": "Europe/Madrid",
                "cooldown_minutes": 30,
            },
            config={},
            # New agents start in dry-run (see docs/agents/centinela.md
            # "Data and models") — the owner switches it to live once
            # satisfied with what it reports.
            mode="dry_run",
            autonomy={
                "scan_agents": 0,
                "save_health_report": 0,
                "notify_stalled_agents": 2,
            },
            limits={"running_timeout_minutes": 10},
        )
        session.add(centinela)
        session.commit()
