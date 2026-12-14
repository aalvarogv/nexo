import pytest
from sqlmodel import Session

from app.agents.core.executors import (
    DuplicateActionExecutorError,
    get_action_executor,
    register_action_executor,
)
from app.agents.models import Agent, AgentRun, ProposedAction


def test_register_and_get_action_executor() -> None:
    @register_action_executor("test_executors_registered_action")
    def _execute(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        _proposed_action: ProposedAction,
    ) -> None:
        pass

    executor = get_action_executor("test_executors_registered_action")
    assert executor is _execute


def test_get_action_executor_returns_none_for_an_unregistered_action_type() -> None:
    assert get_action_executor("test_executors_never_registered") is None


def test_duplicate_registration_raises() -> None:
    @register_action_executor("test_executors_duplicate_action")
    def _first(
        _session: Session,
        _agent: Agent,
        _run: AgentRun,
        _proposed_action: ProposedAction,
    ) -> None:
        pass

    with pytest.raises(DuplicateActionExecutorError):

        @register_action_executor("test_executors_duplicate_action")
        def _second(
            _session: Session,
            _agent: Agent,
            _run: AgentRun,
            _proposed_action: ProposedAction,
        ) -> None:
            pass
