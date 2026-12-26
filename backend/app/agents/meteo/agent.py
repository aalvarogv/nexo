from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import propose_action
from app.agents.core.runner import StepLogger
from app.agents.meteo.client import fetch_forecast
from app.agents.meteo.location import load_location
from app.agents.meteo.normalise import normalise_forecast
from app.agents.meteo.providers import normalise_met_norway_forecast
from app.agents.models import Agent, AgentRun

# docs/agents/meteo.md "Limits and failure handling" / ADR 0019.
_PROVIDER_NAMES = {"open-meteo": "Open-Meteo", "met-norway": "MET Norway"}

# See docs/agents/meteo.md "Actions and autonomy": anything not listed here
# (tasks, messages, external changes) falls back to forbidden (level 4) in
# the rules engine, by design — Meteo never does anything else.
FETCH_FORECAST = "fetch_forecast"
STORE_FORECAST_SNAPSHOT = "store_forecast_snapshot"


@register_agent("meteo", data_sensitivity="public")
def run_meteo(step_logger: StepLogger, agent: Agent, run: AgentRun) -> AgentRunResult:
    with step_logger.step("Load configuration") as step:
        location = load_location(agent)
        step.detail = f"{location.name}, {location.country}"

    with step_logger.step("Fetch forecast") as step:
        fetch_gate = propose_action(
            step_logger.session,
            agent,
            run,
            FETCH_FORECAST,
            f"Fetch 3-day forecast for {location.name} from Open-Meteo",
        )
        result = fetch_gate.execute(lambda: fetch_forecast(location))
        # Fetching is level 0 (inform only), always executed regardless of
        # mode — see docs/agents/architecture.md §4 — so this never actually
        # happens in practice; it's here for the type checker.
        if result is None:
            raise RuntimeError("fetch_forecast was not executed (unexpected)")
        step.detail = f"Fetched 3-day forecast from {_PROVIDER_NAMES[result.provider]}"

    with step_logger.step("Validate and normalise data") as step:
        normalise = (
            normalise_forecast
            if result.provider == "open-meteo"
            else normalise_met_norway_forecast
        )
        snapshot = normalise(result.raw, location)
        step.detail = f"Normalised {len(snapshot.days)} days ({result.provider})"

    with step_logger.step("Save forecast snapshot"):
        store_gate = propose_action(
            step_logger.session,
            agent,
            run,
            STORE_FORECAST_SNAPSHOT,
            f"Store the normalised {location.name} forecast snapshot",
        )
        output = store_gate.execute(lambda: snapshot.model_dump(mode="json"))

    today = snapshot.days[0]
    summary = (
        f"{location.name}: {today.temperature_min_c:.0f}-"
        f"{today.temperature_max_c:.0f}°C, "
        f"{today.precipitation_probability_max_pct:.0f}% rain"
    )
    return AgentRunResult(summary=summary, output=output)
