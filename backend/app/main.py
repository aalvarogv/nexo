import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import sentry_sdk
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.routing import APIRoute
from sqlmodel import Session, col, select
from starlette.middleware.cors import CORSMiddleware

from app.agents.core.runner import AgentNotRegisteredError
from app.agents.core.scheduler import trigger_scheduled_run
from app.agents.models import Agent
from app.api.main import api_router
from app.core.config import settings
from app.core.db import engine

FRONTEND_DIR = Path(__file__).parent / "frontend"


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


def _run_scheduled_agent(agent_id: uuid.UUID) -> None:
    with Session(engine) as session:
        agent = session.get(Agent, agent_id)
        if agent is None:
            return
        try:
            trigger_scheduled_run(session, agent)
        except AgentNotRegisteredError:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Starts the local-dev scheduler (see ADR 0003); production relies on
    GitHub Actions calling `/agents/trigger-due` hourly instead (ADR 0006)."""
    scheduler = None
    if settings.ENABLE_AGENT_SCHEDULER:
        scheduler = AsyncIOScheduler()
        with Session(engine) as session:
            agents = session.exec(
                select(Agent).where(col(Agent.schedule).is_not(None))
            ).all()
            for agent in agents:
                schedule = agent.schedule or {}
                # `daily_at` may be one time ("09:00") or several
                # (["09:00", "17:00"], see app.agents.core.scheduler):
                # one cron job per time, since APScheduler's own
                # comma-separated field would cross-produce if the times
                # didn't all share the same minute.
                raw_times = schedule.get("daily_at", "09:00")
                times = raw_times if isinstance(raw_times, list) else [raw_times]
                for daily_at in times:
                    hour, minute = (int(part) for part in daily_at.split(":"))
                    cron_kwargs: dict[str, Any] = {
                        "hour": hour,
                        "minute": minute,
                        "timezone": ZoneInfo(schedule.get("timezone", "Europe/Madrid")),
                    }
                    # Additive, see app.agents.core.scheduler._day_matches:
                    # a daily agent's schedule simply never sets this key.
                    if "day_of_week" in schedule:
                        cron_kwargs["day_of_week"] = schedule["day_of_week"]
                    scheduler.add_job(
                        _run_scheduled_agent,
                        CronTrigger(**cron_kwargs),
                        args=[agent.id],
                        id=f"agent-schedule-{agent.slug}-{hour:02d}{minute:02d}",
                    )
        scheduler.start()
    yield
    if scheduler is not None:
        scheduler.shutdown()


if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
    # No request bodies or PII in error reports: some bodies carry private
    # data (Apple Health totals, check-in answers, the CV).
    sentry_sdk.init(
        dsn=str(settings.SENTRY_DSN),
        enable_tracing=True,
        send_default_pii=False,
        max_request_body_size="never",
    )

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.frontend("/", directory=FRONTEND_DIR)
