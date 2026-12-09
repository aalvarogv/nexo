from collections.abc import Callable
from typing import TYPE_CHECKING, Any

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


def register_agent(slug: str) -> Callable[[AgentHandler], AgentHandler]:
    """Decorator that registers an agent implementation under `agent.slug`."""

    def decorator(handler: AgentHandler) -> AgentHandler:
        if slug in _registry:
            raise ValueError(f"agent '{slug}' is already registered")
        _registry[slug] = handler
        return handler

    return decorator


def get_agent_handler(slug: str) -> AgentHandler | None:
    return _registry.get(slug)
