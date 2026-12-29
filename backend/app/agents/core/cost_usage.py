"""Cost and usage for the Agents overview's "Cost and usage" card
(docs/design/ui-review-decisions.md, Agents section). Nexo never uses a
paid API — `euros_spent_this_month` is always 0.0, not a computed sum —
but several of the six metrics the review names have no real data source
in this app at all (GitHub Actions minutes, Neon storage, Render hours are
platform-side numbers this backend has no API for). Those ship as
`tracked=False` rather than a fabricated number; see GitHub issue #67 if
one of them ever gets a real source worth wiring up.
"""

from datetime import datetime

from sqlmodel import Session, col, select

from app.agents.models import Agent, AgentRun, CostUsageMetricPublic, LlmCall


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def build_cost_usage(session: Session, now: datetime) -> list[CostUsageMetricPublic]:
    since = _month_start(now)

    gemini_calls = len(
        session.exec(
            select(LlmCall).where(
                LlmCall.provider == "gemini", col(LlmCall.created_at) >= since
            )
        ).all()
    )

    meteo = session.exec(select(Agent).where(Agent.slug == "meteo")).first()
    weather_calls: int | None = None
    if meteo is not None:
        # One run that actually fetched a forecast is ~one Open-Meteo/MET
        # Norway call — an approximation (ADR 0019's fallback path can add
        # a second call on the same run), not an exact request count.
        weather_calls = len(
            session.exec(
                select(AgentRun).where(
                    AgentRun.agent_id == meteo.id,
                    AgentRun.status == "succeeded",
                    col(AgentRun.started_at) >= since,
                )
            ).all()
        )

    return [
        CostUsageMetricPublic(
            name="Gemini calls",
            value=float(gemini_calls),
            unit="calls",
            tracked=True,
        ),
        CostUsageMetricPublic(
            name="Weather API calls",
            value=float(weather_calls) if weather_calls is not None else None,
            unit="calls",
            tracked=weather_calls is not None,
        ),
        CostUsageMetricPublic(
            name="Ollama CPU time", value=None, unit="hours", tracked=False
        ),
        CostUsageMetricPublic(
            name="GitHub Actions minutes", value=None, unit="minutes", tracked=False
        ),
        CostUsageMetricPublic(
            name="Neon storage", value=None, unit="GB", tracked=False
        ),
        CostUsageMetricPublic(
            name="Render hours", value=None, unit="hours", tracked=False
        ),
    ]
