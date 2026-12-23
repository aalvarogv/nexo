from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from app.agents.core.llm import Sensitivity
from app.agents.models import Agent, AgentRun

if TYPE_CHECKING:
    from app.agents.core.runner import StepLogger


class AgentRunResult:
    def __init__(
        self, summary: str | None = None, output: dict[str, Any] | None = None
    ) -> None:
        self.summary = summary
        self.output = output


# An agent implementation: given a step logger, its own Agent row (for
# config) and the current AgentRun (for proposing actions against), runs
# its work and returns the run's outcome, or raises on failure.
AgentHandler = Callable[["StepLogger", Agent, AgentRun], AgentRunResult]

_registry: dict[str, AgentHandler] = {}
_data_sensitivity: dict[str, Sensitivity] = {}


def register_agent(
    slug: str, *, data_sensitivity: Sensitivity = "private"
) -> Callable[[AgentHandler], AgentHandler]:
    """Decorator that registers an agent implementation under `agent.slug`.

    `data_sensitivity` says whether what the agent works with may leave
    Nexo (e.g. in a Telegram notification). It defaults to private, so an
    agent that doesn't say is treated as handling personal data.
    """

    def decorator(handler: AgentHandler) -> AgentHandler:
        if slug in _registry:
            raise ValueError(f"agent '{slug}' is already registered")
        _registry[slug] = handler
        _data_sensitivity[slug] = data_sensitivity
        return handler

    return decorator


def get_agent_handler(slug: str) -> AgentHandler | None:
    return _registry.get(slug)


def get_agent_data_sensitivity(slug: str) -> Sensitivity:
    return _data_sensitivity.get(slug, "private")
