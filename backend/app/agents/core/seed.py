from sqlmodel import Session, select

from app.agents.core.evals import seed_eval_cases
from app.agents.florentino.eval_cases import FLORENTINO_EVAL_CASES
from app.agents.models import Agent, Department
from app.agents.mourinho.eval_cases import MOURINHO_EVAL_CASES
from app.agents.pat.eval_cases import PAT_EVAL_CASES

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

    # See docs/decisions/0003-meteo-scheduling.md and
    # docs/agents/meteo.md "Limits and failure handling". The scheduler
    # falls back to these same values in code, so an agent row seeded
    # before this point (e.g. the already-live database) keeps working
    # without a manual data fix.
    meteo_schedule = {
        "daily_at": ["09:00", "17:00"],
        "timezone": "Europe/Madrid",
        "cooldown_minutes": 30,
        # One retry 45 min after a failed fetch (429/timeout/network),
        # then silence until the next slot — see app.agents.meteo.client
        # and app.agents.core.scheduler.is_due.
        "retry_minutes": 45,
        # Open-Meteo's free tier has no retry budget to spare for
        # impatient manual clicks, unlike every other agent (ADR 0003).
        "manual_respects_cooldown": True,
    }
    meteo = session.exec(select(Agent).where(Agent.slug == "meteo")).first()
    if not meteo:
        meteo = Agent(
            department_id=department.id,
            slug="meteo",
            name="Meteo",
            description=(
                "Fetches the weather forecast for today and the next two days."
            ),
            schedule=meteo_schedule,
            config={
                "stale_after_minutes": 60,
                # Centinela still flags Meteo "stalled" after its usual
                # 60-minute grace (so a genuine bug is still caught and
                # can still be retriggered/circuit-broken promptly) — but
                # only *notifies* about it after 12h, since a 429 or
                # network blip is transient, not evidence Meteo itself is
                # stuck (docs/agents/centinela.md).
                "notify_after_minutes": 720,
            },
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
    elif meteo.schedule != meteo_schedule:
        # For a Meteo seeded before the two-slot schedule and the
        # scheduled retry existed.
        meteo.schedule = meteo_schedule
        if "notify_after_minutes" not in meteo.config:
            meteo.config = {**meteo.config, "notify_after_minutes": 720}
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
                # Block 6 playbook actions (docs/decisions/0012-centinela-playbooks.md).
                "retrigger_schedule": 2,
                "circuit_breaker_pause": 2,
                "propose_reenable": 3,
                "notify_local_worker_offline": 2,
            },
            limits={"running_timeout_minutes": 10},
        )
        session.add(centinela)
        session.commit()

    elif "notify_local_worker_offline" not in centinela.autonomy:
        # For a Centinela seeded before this check existed. Same level as
        # notify_stalled_agents: an observation, not an action with side
        # effects, so it never needs an approval.
        centinela.autonomy = {
            **centinela.autonomy,
            "notify_local_worker_offline": 2,
        }
        session.add(centinela)
        session.commit()

    health_department = session.exec(
        select(Department).where(Department.name == "Health")
    ).first()
    if not health_department:
        health_department = Department(name="Health", colour="green")
        session.add(health_department)
        session.commit()
        session.refresh(health_department)

    baymax = session.exec(select(Agent).where(Agent.slug == "baymax")).first()
    if not baymax:
        baymax = Agent(
            department_id=health_department.id,
            slug="baymax",
            name="Baymax",
            description=(
                "Syncs sleep, steps and workouts from Garmin and fills linked habits."
            ),
            # Before the owner's day starts, so linked habits (e.g. a steps
            # goal) are already filled by the time the Today screen is
            # checked — see docs/agents/baymax.md.
            schedule={
                "daily_at": "07:00",
                "timezone": "Europe/Madrid",
                "cooldown_minutes": 30,
            },
            config={},
            # New agents start in dry-run (see docs/agents/baymax.md "Data
            # and models") — the owner switches it to live once satisfied
            # with what it would fill.
            mode="dry_run",
            autonomy={"fetch_daily_summary": 0, "fill_habit_entries": 1},
            limits={"running_timeout_minutes": 10},
        )
        session.add(baymax)
        session.commit()

    communication_department = session.exec(
        select(Department).where(Department.name == "Communication")
    ).first()
    if not communication_department:
        communication_department = Department(name="Communication", colour="violet")
        session.add(communication_department)
        session.commit()
        session.refresh(communication_department)

    pat = session.exec(select(Agent).where(Agent.slug == "pat")).first()
    if not pat:
        pat = Agent(
            department_id=communication_department.id,
            slug="pat",
            name="Pat",
            description=(
                "Reads new mail, classifies and summarises it, and extracts dates "
                "and tasks."
            ),
            # Morning, after the owner's PC is usually on (in worker mode the
            # scheduled run only does maintenance; see docs/agents/pat.md).
            schedule={
                "daily_at": "08:00",
                "timezone": "Europe/Madrid",
                "cooldown_minutes": 30,
            },
            # Retention: ADR 0015. `important_senders` is owner data, set from
            # the agent's config in the UI, never in code.
            config={"retention_days": 30, "important_senders": []},
            mode="dry_run",
            # No send action exists at all, not even a denied one.
            autonomy={"fetch_new_mail": 0, "store_mail": 1, "draft_reply": 3},
            limits={"running_timeout_minutes": 10},
        )
        session.add(pat)
        session.commit()

    elif "draft_reply" not in pat.autonomy:
        # Block 7b, for a Pat seeded before drafts existed. Level 3 is the
        # only level drafts ever get: each one waits for the owner.
        pat.autonomy = {**pat.autonomy, "draft_reply": 3}
        session.add(pat)
        session.commit()

    seed_eval_cases(session, "pat", PAT_EVAL_CASES)

    organisation_department = session.exec(
        select(Department).where(Department.name == "Organisation")
    ).first()
    if not organisation_department:
        organisation_department = Department(name="Organisation", colour="amber")
        session.add(organisation_department)
        session.commit()
        session.refresh(organisation_department)

    if not session.exec(select(Agent).where(Agent.slug == "florentino")).first():
        session.add(
            Agent(
                department_id=organisation_department.id,
                slug="florentino",
                name="Florentino",
                description=(
                    "Collects job offers, scores them against your profile and CV, "
                    "tracks your applications and briefs you on each company."
                ),
                schedule={
                    "daily_at": "09:00",
                    "timezone": "Europe/Madrid",
                    "cooldown_minutes": 60,
                },
                # The requirements profile is owner data, edited in the UI;
                # these are neutral defaults, not anyone's real preferences.
                config={
                    "profile": {
                        "roles": [],
                        "locations": [],
                        "remote_ok": True,
                        "keywords": [],
                        "seniority": "junior",
                        "excluded_companies": [],
                        "min_score": 50,
                    }
                },
                mode="dry_run",
                # Applying to an offer is not an action at all: Florentino
                # never submits anything. Status changes wait for the owner.
                autonomy={
                    "fetch_offers": 0,
                    "fetch_company_news": 0,
                    "store_offers": 1,
                    "store_company_news": 1,
                    "notify_offers": 2,
                    "notify_follow_up": 2,
                    "update_application_status": 3,
                },
                limits={"running_timeout_minutes": 10},
            )
        )
        session.commit()

    seed_eval_cases(session, "florentino", FLORENTINO_EVAL_CASES)

    business_department = session.exec(
        select(Department).where(Department.name == "Business")
    ).first()
    if not business_department:
        business_department = Department(name="Business", colour="orange")
        session.add(business_department)
        session.commit()
        session.refresh(business_department)

    if not session.exec(select(Agent).where(Agent.slug == "mourinho")).first():
        session.add(
            Agent(
                department_id=business_department.id,
                slug="mourinho",
                name="Mourinho",
                description=(
                    "Plans next week's LinkedIn posts from your check-ins and target "
                    "roles, and drafts them for you to edit. Never posts."
                ),
                # Sunday evening: next week's plan is ready before Monday.
                schedule={
                    "daily_at": "19:00",
                    "day_of_week": "sun",
                    "timezone": "Europe/Madrid",
                    "cooldown_minutes": 60,
                },
                # use_target_roles: off until the owner opts in, since
                # Florentino's roles reveal a job search (docs/agents/mourinho.md).
                config={
                    "posts_per_week": 3,
                    "post_time": "08:30",
                    "themes": [],
                    "use_target_roles": False,
                },
                mode="dry_run",
                # No posting action exists at all, not even a denied one.
                autonomy={"read_inputs": 0, "store_plan": 1, "notify_plan": 2},
                limits={"running_timeout_minutes": 5},
            )
        )
        session.commit()

    seed_eval_cases(session, "mourinho", MOURINHO_EVAL_CASES)
