from app.agents.meteo.schemas import LocationConfig
from app.agents.models import Agent

# docs/agents/meteo.md: default location until the owner picks another one.
DEFAULT_LOCATION = LocationConfig(
    name="Madrid",
    country="Spain",
    latitude=40.4168,
    longitude=-3.7038,
    timezone="Europe/Madrid",
)


def load_location(agent: Agent) -> LocationConfig:
    raw = agent.config.get("location")
    if not raw:
        return DEFAULT_LOCATION
    return LocationConfig.model_validate(raw)
