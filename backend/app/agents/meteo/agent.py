from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.runner import StepLogger
from app.agents.meteo.client import fetch_forecast
from app.agents.meteo.location import load_location
from app.agents.meteo.normalise import normalise_forecast
from app.agents.models import Agent


@register_agent("meteo")
def run_meteo(step_logger: StepLogger, agent: Agent) -> AgentRunResult:
    with step_logger.step("Load configuration") as step:
        location = load_location(agent)
        step.detail = f"{location.name}, {location.country}"

    with step_logger.step("Fetch forecast") as step:
        raw_forecast = fetch_forecast(location)
        step.detail = "Fetched 3-day forecast from Open-Meteo"

    with step_logger.step("Validate and normalise data") as step:
        snapshot = normalise_forecast(raw_forecast, location)
        step.detail = f"Normalised {len(snapshot.days)} days"

    with step_logger.step("Save forecast snapshot"):
        output = snapshot.model_dump(mode="json")

    today = snapshot.days[0]
    summary = (
        f"{location.name}: {today.temperature_min_c:.0f}-"
        f"{today.temperature_max_c:.0f}°C, "
        f"{today.precipitation_probability_max_pct:.0f}% rain"
    )
    return AgentRunResult(summary=summary, output=output)
