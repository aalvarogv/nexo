from app.agents.centinela.playbooks import HealthScenario, decide_playbook_action


def _scenario(**overrides: object) -> HealthScenario:
    defaults: dict[str, object] = {
        "stalled": False,
        "never_succeeded": False,
        "consecutive_failures": 0,
        "status": "idle",
        "paused_by_centinela": False,
        "hours_since_paused": None,
        "retriggered_today": False,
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
