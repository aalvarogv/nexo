from pydantic import BaseModel
from sqlmodel import Session

from app.agents.core.cost_usage import build_cost_usage
from app.agents.core.llm import _log_llm_call
from app.agents.models import AgentRun
from app.agents.providers.base import StructuredResult
from app.models import get_datetime_utc
from tests.utils.agent import create_test_agent


class _Diagnosis(BaseModel):
    ok: bool


def test_untracked_metrics_are_honest_not_fabricated(db: Session) -> None:
    metrics = build_cost_usage(db, get_datetime_utc())
    by_name = {m.name: m for m in metrics}

    for name in (
        "Ollama CPU time",
        "GitHub Actions minutes",
        "Neon storage",
        "Render hours",
    ):
        assert by_name[name].tracked is False
        assert by_name[name].value is None


def test_gemini_calls_this_month_counts_real_llm_calls(db: Session) -> None:
    agent = create_test_agent(db)
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    result = StructuredResult(
        data=_Diagnosis(ok=True),
        model="gemini-2.5-flash",
        input_tokens=1,
        output_tokens=1,
        latency_ms=1,
    )
    _log_llm_call(db, run, "gemini", result)

    metrics = build_cost_usage(db, get_datetime_utc())
    gemini = next(m for m in metrics if m.name == "Gemini calls")

    assert gemini.tracked is True
    assert gemini.value is not None and gemini.value >= 1


def test_weather_calls_tracked_state_matches_whether_a_meteo_agent_exists(
    db: Session,
) -> None:
    # Whether a "meteo"-slugged agent exists depends on which other test
    # modules already ran in this session-scoped `db` (ADR 0014) — assert
    # the invariant (tracked iff there's a real value), not a hardcoded
    # yes/no that would make this test order-dependent.
    metrics = build_cost_usage(db, get_datetime_utc())
    weather = next(m for m in metrics if m.name == "Weather API calls")
    assert weather.tracked == (weather.value is not None)
    if weather.tracked:
        assert weather.value is not None and weather.value >= 0
