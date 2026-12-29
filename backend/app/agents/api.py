import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlmodel import Session, col, func, select

from app.agents.core.approvals import (
    ApprovalExecutionFailedError,
    ApprovalNotPendingError,
    InvalidEditedPayloadError,
    NoActionExecutorError,
    PayloadNotEditableError,
    build_approval_public,
    decide_approval,
    expire_pending_approvals,
    list_approvals,
)
from app.agents.core.cost_usage import build_cost_usage
from app.agents.core.handoffs import build_recent_handoffs
from app.agents.core.llm import (
    LLM_JOB_LEASE_MINUTES,
    check_local_worker_health,
    claim_next_llm_job,
    complete_llm_job,
    count_missed_runs_last_7_days,
    count_pending_llm_jobs,
)
from app.agents.core.overview import build_overview
from app.agents.core.runner import (
    AgentAlreadyRunningError,
    AgentCooldownError,
    AgentNotRegisteredError,
    AgentPausedError,
    in_cooldown,
    run_agent,
)
from app.agents.core.scheduler import trigger_scheduled_run
from app.agents.core.staleness import is_stale, latest_successful_run
from app.agents.core.stats import build_agent_stats, period_start
from app.agents.core.timeline import build_timeline
from app.agents.meteo.schemas import MeteoForecastPublic
from app.agents.models import (
    Agent,
    AgentHandoffsPublic,
    AgentOverviewPublic,
    AgentPublic,
    AgentRefreshResult,
    AgentRun,
    AgentRunPublic,
    AgentRunsPublic,
    AgentRunWithSteps,
    AgentsOverviewPublic,
    AgentsPublic,
    AgentsStatsPublic,
    AgentsTriggerDueResult,
    AgentTimelinePublic,
    AgentTriggerDueEntry,
    AgentUpdate,
    Approval,
    ApprovalDecision,
    ApprovalPublic,
    ApprovalsPublic,
    CostUsagePublic,
    Department,
    DepartmentPublic,
    DepartmentsPublic,
    LlmJob,
    LlmJobClaim,
    LlmJobCompletion,
    LlmJobSettings,
    LocalWorkerStatusPublic,
    Notification,
    NotificationPublic,
    NotificationsPublic,
    ProposedAction,
)
from app.api.deps import CurrentUser, SchedulerTokenDep, SessionDep, WorkerTokenDep
from app.core.db import engine
from app.models import get_datetime_utc

VALID_STATS_PERIOD_DAYS = (7, 30)
VALID_APPROVAL_STATUSES = ("pending", "approved", "rejected", "expired", "failed")

router = APIRouter(prefix="/agents", tags=["agents"])

# Owner-settable via PATCH /agents/{id}; "running" and "error" are set by
# the agent's own runs (see app.agents.core.runner.run_agent).
_PATCHABLE_STATUSES = {"idle", "paused"}
_VALID_MODES = {"dry_run", "live"}


@router.get("/departments", response_model=DepartmentsPublic)
def read_departments(session: SessionDep, _current_user: CurrentUser) -> Any:
    departments = session.exec(select(Department).order_by(col(Department.name))).all()
    data = [DepartmentPublic.model_validate(d) for d in departments]
    return DepartmentsPublic(data=data, count=len(data))


@router.get("/", response_model=AgentsPublic)
def read_agents(session: SessionDep, _current_user: CurrentUser) -> Any:
    agents = session.exec(select(Agent).order_by(col(Agent.name))).all()
    data = [AgentPublic.model_validate(a) for a in agents]
    return AgentsPublic(data=data, count=len(data))


@router.get("/overview", response_model=AgentsOverviewPublic)
def read_agents_overview(session: SessionDep, _current_user: CurrentUser) -> Any:
    agents = session.exec(select(Agent).order_by(col(Agent.name))).all()
    data = [build_overview(session, agent) for agent in agents]
    return AgentsOverviewPublic(data=data, count=len(data))


@router.get("/handoffs", response_model=AgentHandoffsPublic)
def read_agent_handoffs(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Agent-to-agent hand-offs in the last 24 hours, grouped and counted,
    for the Agents control room."""
    return AgentHandoffsPublic(data=build_recent_handoffs(session))


# Registered before /{agent_id}: FastAPI matches path segments as plain
# strings before validating their type, so a literal route with the same
# depth must come first or "notifications" gets fed to agent_id and 422s.
@router.get("/notifications", response_model=NotificationsPublic)
def read_notifications(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = 0,
    limit: int = 20,
) -> Any:
    count_statement = select(func.count()).select_from(Notification)
    count = session.exec(count_statement).one()
    unread_count = session.exec(
        select(func.count())
        .select_from(Notification)
        .where(col(Notification.read_at).is_(None))
    ).one()
    notifications = session.exec(
        select(Notification)
        .order_by(col(Notification.created_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    data = [NotificationPublic.model_validate(n) for n in notifications]
    return NotificationsPublic(data=data, count=count, unread_count=unread_count)


@router.post("/notifications/{notification_id}/read", response_model=NotificationPublic)
def mark_notification_read(
    session: SessionDep, _current_user: CurrentUser, notification_id: uuid.UUID
) -> Any:
    notification = session.get(Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    if notification.read_at is None:
        notification.read_at = get_datetime_utc()
        session.add(notification)
        session.commit()
        session.refresh(notification)
    return notification


@router.get("/stats", response_model=AgentsStatsPublic)
def read_agents_stats(
    session: SessionDep,
    _current_user: CurrentUser,
    period_days: int = 7,
    department_id: uuid.UUID | None = None,
) -> Any:
    if period_days not in VALID_STATS_PERIOD_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"period_days must be one of {VALID_STATS_PERIOD_DAYS}",
        )

    statement = select(Agent).order_by(col(Agent.name))
    if department_id is not None:
        statement = statement.where(Agent.department_id == department_id)
    agents = session.exec(statement).all()

    now = get_datetime_utc()
    since = period_start(now, period_days)
    data = [build_agent_stats(session, agent, since, now) for agent in agents]
    return AgentsStatsPublic(period_days=period_days, data=data)


@router.get("/approvals", response_model=ApprovalsPublic)
def read_approvals(
    session: SessionDep,
    _current_user: CurrentUser,
    status: str | None = None,
    agent_id: uuid.UUID | None = None,
    resolved_since: datetime | None = None,
) -> Any:
    if status is not None and status not in VALID_APPROVAL_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of {VALID_APPROVAL_STATUSES}",
        )

    expire_pending_approvals(session)
    data = list_approvals(session, status, agent_id, resolved_since=resolved_since)
    return ApprovalsPublic(data=data, count=len(data))


@router.get("/timeline", response_model=AgentTimelinePublic)
def read_agent_timeline(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Today's cross-agent run timeline for the Agents overview — see
    app.agents.core.timeline.build_timeline."""
    now = get_datetime_utc()
    return AgentTimelinePublic(
        day=now.date(), now=now, blocks=build_timeline(session, now)
    )


@router.get("/cost-usage", response_model=CostUsagePublic)
def read_cost_usage(session: SessionDep, _current_user: CurrentUser) -> Any:
    """What this month has cost (always €0.00 — Nexo never calls a paid
    API) and usage against each free-tier limit this backend can actually
    measure — see app.agents.core.cost_usage."""
    now = get_datetime_utc()
    return CostUsagePublic(
        euros_spent_this_month=0.0, metrics=build_cost_usage(session, now)
    )


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalPublic)
def decide_approval_now(
    session: SessionDep,
    _current_user: CurrentUser,
    approval_id: uuid.UUID,
    decision_in: ApprovalDecision,
) -> Any:
    approval = session.get(Approval, approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    proposed_action = session.get(ProposedAction, approval.proposed_action_id)
    if not proposed_action:
        raise HTTPException(status_code=404, detail="Proposed action not found")
    run = session.get(AgentRun, proposed_action.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    agent = session.get(Agent, run.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    try:
        decide_approval(
            session,
            approval,
            proposed_action,
            agent,
            run,
            decision=decision_in.decision,
            edited_payload=decision_in.edited_payload,
        )
    except ApprovalNotPendingError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ApprovalExecutionFailedError as error:
        # Already recorded as "failed"; the action's current state
        # conflicted with what it needed (e.g. the target was resumed by
        # hand), so it's a conflict, not a server error.
        raise HTTPException(
            status_code=409, detail=f"approved, but the action failed: {error}"
        ) from error
    except InvalidEditedPayloadError as error:
        raise HTTPException(status_code=422, detail=error.errors) from error
    except PayloadNotEditableError as error:
        raise HTTPException(
            status_code=422,
            detail=f"{error} has no payload schema, so its payload can't be edited",
        ) from error
    except NoActionExecutorError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return build_approval_public(session, approval)


@router.get("/llm-jobs/settings", response_model=LlmJobSettings)
def read_llm_job_settings(_worker_token: WorkerTokenDep) -> Any:
    """What the worker must fit within, read once at its startup: the
    lease is defined here, the model timeout on the worker's machine, so
    the backend is the source of truth and the worker checks itself
    against it (fails fast rather than having every slow job reclaimed).
    """
    return LlmJobSettings(lease_seconds=LLM_JOB_LEASE_MINUTES * 60)


@router.get("/llm-jobs/status", response_model=LocalWorkerStatusPublic)
def read_local_worker_status(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Whether the local Ollama worker looks offline, for any screen whose
    content depends on a private LLM job to show a factual state instead
    of an empty or stuck-looking one (docs/agents/architecture.md §5).
    """
    health = check_local_worker_health(session)
    return LocalWorkerStatusPublic(
        pending_since=health.pending_since,
        offline=health.offline,
        queue_length=count_pending_llm_jobs(session),
        missed_runs_last_7_days=count_missed_runs_last_7_days(session),
    )


@router.post("/llm-jobs/claim", response_model=LlmJobClaim | None)
def claim_llm_job(session: SessionDep, _worker_token: WorkerTokenDep) -> Any:
    """Called by the local Ollama worker (see docs/decisions/0011-local-worker.md)
    polling for private-sensitivity LLM calls. Returns the oldest pending
    job, or nothing — "nothing to do yet" is a normal empty response, not
    an error, same as `/trigger-due`'s per-agent "skipped" entries.
    """
    job = claim_next_llm_job(session)
    return job


@router.post("/llm-jobs/{job_id}/complete", status_code=204)
def complete_llm_job_now(
    session: SessionDep,
    _worker_token: WorkerTokenDep,
    job_id: uuid.UUID,
    completion: LlmJobCompletion,
) -> None:
    job = session.get(LlmJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != "claimed":
        raise HTTPException(
            status_code=409, detail=f"Job is '{job.status}', not claimed"
        )
    complete_llm_job(session, job, result=completion.result, error=completion.error)


@router.get("/{agent_id}", response_model=AgentOverviewPublic)
def read_agent(
    session: SessionDep, _current_user: CurrentUser, agent_id: uuid.UUID
) -> Any:
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return build_overview(session, agent)


@router.patch("/{agent_id}", response_model=AgentPublic)
def update_agent(
    session: SessionDep,
    _current_user: CurrentUser,
    agent_id: uuid.UUID,
    agent_in: AgentUpdate,
) -> Any:
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    update_dict = agent_in.model_dump(exclude_unset=True)
    if "status" in update_dict and update_dict["status"] not in _PATCHABLE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"status must be one of {sorted(_PATCHABLE_STATUSES)}",
        )
    if "mode" in update_dict and update_dict["mode"] not in _VALID_MODES:
        raise HTTPException(
            status_code=400, detail=f"mode must be one of {sorted(_VALID_MODES)}"
        )

    agent.sqlmodel_update(update_dict)
    session.add(agent)
    session.commit()
    session.refresh(agent)
    return agent


@router.post("/{agent_id}/run", response_model=AgentRunPublic)
def run_agent_now(
    session: SessionDep, _current_user: CurrentUser, agent_id: uuid.UUID
) -> Any:
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    try:
        return run_agent(session, agent, trigger="manual")
    except (AgentPausedError, AgentAlreadyRunningError, AgentCooldownError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AgentNotRegisteredError as error:
        raise HTTPException(status_code=501, detail=str(error)) from error


@router.post("/trigger-due", response_model=AgentsTriggerDueResult)
def trigger_due_agents(session: SessionDep, _scheduler_token: SchedulerTokenDep) -> Any:
    """Called hourly by the GitHub Actions workflow (see ADR 0006).

    Checks every scheduled agent in one call and runs whichever are due,
    rather than one endpoint (and one workflow) per agent. Never errors just
    because it isn't an agent's turn yet: "not due" is a normal, per-agent
    `status: "skipped"` entry, not a failure.

    Also expires overdue pending approvals (deny on expiry) — piggybacking
    on this hourly sweep instead of a separate scheduled job.
    """
    expire_pending_approvals(session)
    agents = session.exec(
        select(Agent).where(col(Agent.schedule).is_not(None)).order_by(col(Agent.name))
    ).all()

    entries: list[AgentTriggerDueEntry] = []
    for agent in agents:
        try:
            result = trigger_scheduled_run(session, agent)
        except AgentNotRegisteredError as error:
            entries.append(
                AgentTriggerDueEntry(slug=agent.slug, status="error", reason=str(error))
            )
            continue
        if not result.ran:
            entries.append(
                AgentTriggerDueEntry(
                    slug=agent.slug, status="skipped", reason=result.reason
                )
            )
        else:
            assert result.run is not None
            entries.append(
                AgentTriggerDueEntry(
                    slug=agent.slug, status="ran", run_id=result.run.id
                )
            )
    return AgentsTriggerDueResult(data=entries)


@router.get("/{agent_id}/runs", response_model=AgentRunsPublic)
def read_agent_runs(
    session: SessionDep,
    _current_user: CurrentUser,
    agent_id: uuid.UUID,
    skip: int = 0,
    limit: int = 20,
) -> Any:
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    count_statement = (
        select(func.count()).select_from(AgentRun).where(AgentRun.agent_id == agent_id)
    )
    count = session.exec(count_statement).one()
    runs = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == agent_id)
        .order_by(col(AgentRun.started_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    data = [AgentRunPublic.model_validate(r) for r in runs]
    return AgentRunsPublic(data=data, count=count)


@router.get("/runs/{run_id}", response_model=AgentRunWithSteps)
def read_agent_run(
    session: SessionDep, _current_user: CurrentUser, run_id: uuid.UUID
) -> Any:
    run = session.get(AgentRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/meteo/forecast", response_model=MeteoForecastPublic)
def read_meteo_forecast(session: SessionDep, _current_user: CurrentUser) -> Any:
    agent = session.exec(select(Agent).where(Agent.slug == "meteo")).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Meteo agent not configured")

    latest = latest_successful_run(session, agent)
    if not latest or latest.output is None:
        raise HTTPException(status_code=404, detail="No forecast available yet")
    assert latest.finished_at is not None  # set whenever status == "succeeded"

    now = get_datetime_utc()
    return MeteoForecastPublic(
        **latest.output,
        finished_at=latest.finished_at,
        is_stale=is_stale(agent, latest, now),
        is_running=agent.status == "running",
    )


def _run_event_refresh(agent_id: uuid.UUID) -> None:
    """Runs as a `BackgroundTasks` callback, after the response is sent.

    The request's `SessionDep` is closed by then, so this opens its own
    session rather than reusing it.
    """
    with Session(engine) as session:
        agent = session.get(Agent, agent_id)
        if agent is None:
            return
        try:
            run_agent(session, agent, trigger="event")
        except (
            AgentPausedError,
            AgentAlreadyRunningError,
            AgentCooldownError,
            AgentNotRegisteredError,
        ):
            pass


@router.post("/{slug}/refresh", response_model=AgentRefreshResult)
def refresh_agent(
    session: SessionDep,
    _current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    slug: str,
) -> Any:
    """Stale-while-revalidate: triggers a background run if `agent` is both
    stale and free to run right now, without making the caller wait for it.
    """
    agent = session.exec(select(Agent).where(Agent.slug == slug)).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    if agent.status == "running":
        return AgentRefreshResult(status="running")
    if agent.status == "paused":
        return AgentRefreshResult(status="fresh")

    now = get_datetime_utc()
    latest = latest_successful_run(session, agent)
    if not is_stale(agent, latest, now) or in_cooldown(session, agent, now):
        return AgentRefreshResult(status="fresh")

    background_tasks.add_task(_run_event_refresh, agent.id)
    return AgentRefreshResult(status="refreshing")
