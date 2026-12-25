from sqlmodel import Session

from app.agents.centinela.playbooks import (
    HealthScenario,
    decide_playbook_action,
    last_run_was_transient_failure,
)
from app.agents.models import AgentRun
from tests.utils.agent import create_test_agent


def _scenario(**overrides: object) -> HealthScenario:
    defaults: dict[str, object] = {
        "stalled": False,
        "never_succeeded": False,
        "consecutive_failures": 0,
        "status": "idle",
        "paused_by_centinela": False,
        "hours_since_paused": None,
        "retriggered_today": False,
        "transient_failure": False,
    }
    defaults.update(overrides)
    return HealthScenario(**defaults)  # type: ignore[arg-type]


def test_decide_none_when_healthy() -> None:
    assert decide_playbook_action(_scenario()) == "none"


def test_decide_retrigger_schedule_when_stalled() -> None:
    assert decide_playbook_action(_scenario(stalled=True)) == "retrigger_schedule"


def test_decide_none_once_retrigger_cap_reached_for_the_day() -> None:
    # Still stalled, but already retried once today — don't retry again,
    # the general "Notify stalled agents" step covers it instead.
    scenario = _scenario(stalled=True, retriggered_today=True)

    assert decide_playbook_action(scenario) == "none"


def test_decide_circuit_breaker_pause_on_three_consecutive_failures() -> None:
    scenario = _scenario(consecutive_failures=3)

    assert decide_playbook_action(scenario) == "circuit_breaker_pause"


def test_decide_circuit_breaker_takes_priority_over_retrigger() -> None:
    scenario = _scenario(stalled=True, consecutive_failures=5)

    assert decide_playbook_action(scenario) == "circuit_breaker_pause"


def test_decide_none_for_a_stalled_agent_with_a_transient_failure() -> None:
    # A 429/timeout/network blip (AgentRun.retryable) is not evidence the
    # agent itself is broken — retriggering it would just be another
    # attempt against the same rate limit or outage, see
    # docs/agents/meteo.md "Limits and failure handling".
    scenario = _scenario(stalled=True, transient_failure=True)

    assert decide_playbook_action(scenario) == "none"


def test_decide_retrigger_schedule_for_a_non_transient_failure_when_stalled() -> None:
    # Same as test_decide_retrigger_schedule_when_stalled, spelled out
    # explicitly against the opposite of the case above.
    scenario = _scenario(stalled=True, transient_failure=False)

    assert decide_playbook_action(scenario) == "retrigger_schedule"


def test_decide_none_for_a_manually_paused_agent() -> None:
    scenario = _scenario(status="paused", stalled=True)

    assert decide_playbook_action(scenario) == "none"


def test_decide_none_while_a_centinela_pause_is_within_cooldown() -> None:
    scenario = _scenario(
        status="paused", paused_by_centinela=True, hours_since_paused=5.0
    )

    assert decide_playbook_action(scenario) == "none"


def test_decide_propose_reenable_once_centinela_pause_cooldown_elapses() -> None:
    scenario = _scenario(
        status="paused", paused_by_centinela=True, hours_since_paused=24.0
    )

    assert decide_playbook_action(scenario) == "propose_reenable"


def test_last_run_was_transient_failure_false_with_no_runs(db: Session) -> None:
    agent = create_test_agent(db)

    assert last_run_was_transient_failure(db, agent) is False


def test_last_run_was_transient_failure_true_for_a_retryable_failure(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    db.add(
        AgentRun(agent_id=agent.id, trigger="schedule", status="failed", retryable=True)
    )
    db.commit()

    assert last_run_was_transient_failure(db, agent) is True


def test_last_run_was_transient_failure_false_for_an_ordinary_failure(
    db: Session,
) -> None:
    agent = create_test_agent(db)
    db.add(
        AgentRun(
            agent_id=agent.id, trigger="schedule", status="failed", retryable=False
        )
    )
    db.commit()

    assert last_run_was_transient_failure(db, agent) is False


def test_last_run_was_transient_failure_false_once_it_recovers(db: Session) -> None:
    agent = create_test_agent(db)
    db.add(
        AgentRun(agent_id=agent.id, trigger="schedule", status="failed", retryable=True)
    )
    db.commit()
    db.add(AgentRun(agent_id=agent.id, trigger="schedule", status="succeeded"))
    db.commit()

    assert last_run_was_transient_failure(db, agent) is False
