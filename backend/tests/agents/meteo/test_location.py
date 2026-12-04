import uuid

from app.agents.meteo.location import DEFAULT_LOCATION, load_location
from app.agents.models import Agent


def _agent(config: dict[str, object] | None = None) -> Agent:
    return Agent(
        department_id=uuid.uuid4(),
        slug="meteo-test",
        name="Meteo",
        config=config or {},
    )


def test_load_location_defaults_to_madrid() -> None:
    location = load_location(_agent())

    assert location == DEFAULT_LOCATION


def test_load_location_uses_configured_place() -> None:
    agent = _agent(
        config={
            "location": {
                "name": "Lisbon",
                "country": "Portugal",
                "latitude": 38.7223,
                "longitude": -9.1393,
                "timezone": "Europe/Lisbon",
            }
        }
    )

    location = load_location(agent)

    assert location.name == "Lisbon"
    assert location.timezone == "Europe/Lisbon"
