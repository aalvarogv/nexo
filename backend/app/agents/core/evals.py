"""Runs an agent's registered decision logic against its synthetic eval
cases and scores the result — never a full `run_agent` (architecture.md
§6's runner), since most agents are still deterministic and a real run
has side effects (notifications, proposed actions, live calls) an eval
must not trigger. Every new agent from Block 6 onward registers its pure
decision function here and ships 20-30 synthetic cases for it
(`EvalCase`), the same way it registers with `app.agents.core.registry`
to actually run.
"""

from collections.abc import Callable
from typing import Any

from sqlmodel import Session, col, select

from app.agents.models import EvalCase, EvalResult

# Given one eval case's `input`, returns the agent's decision — whatever
# shape that agent's `expected` column uses (e.g. Centinela: `{"action":
# "pause", ...}`). Comparison against `expected` is plain equality — an
# agent whose decision needs fuzzier scoring isn't built yet.
EvalDecisionFn = Callable[[dict[str, Any]], dict[str, Any]]

_decision_fns: dict[str, EvalDecisionFn] = {}


class DuplicateEvalScorerError(ValueError):
    pass


class NoEvalScorerError(ValueError):
    pass


def register_eval_scorer(agent_slug: str) -> Callable[[EvalDecisionFn], EvalDecisionFn]:
    """Decorator that registers `agent_slug`'s pure decision function."""

    def decorator(fn: EvalDecisionFn) -> EvalDecisionFn:
        if agent_slug in _decision_fns:
            raise DuplicateEvalScorerError(
                f"an eval scorer for '{agent_slug}' is already registered"
            )
        _decision_fns[agent_slug] = fn
        return fn

    return decorator


def get_eval_scorer(agent_slug: str) -> EvalDecisionFn | None:
    return _decision_fns.get(agent_slug)


def seed_eval_cases(
    session: Session, agent_slug: str, cases: list[dict[str, Any]]
) -> None:
    """Keeps `agent_slug`'s stored cases in step with the ones in code,
    by name: new ones are added, changed ones updated, and ones no longer
    in code removed (with their results). Cases are code, not owner data
    — the same rule as the built-in agents' own rows.
    """
    stored = {
        case.name: case
        for case in session.exec(
            select(EvalCase).where(col(EvalCase.agent_slug) == agent_slug)
        ).all()
    }
    wanted = {case["name"]: case for case in cases}
    for name, case in wanted.items():
        existing = stored.get(name)
        if existing is None:
            session.add(
                EvalCase(
                    agent_slug=agent_slug,
                    name=name,
                    input=case["input"],
                    expected=case["expected"],
                )
            )
        elif existing.input != case["input"] or existing.expected != case["expected"]:
            existing.input = case["input"]
            existing.expected = case["expected"]
            session.add(existing)
    for name, existing in stored.items():
        if name not in wanted:
            session.delete(existing)
    session.commit()


def run_eval_suite(session: Session, agent_slug: str) -> list[EvalResult]:
    """Scores every case currently stored for `agent_slug` and stores one
    new EvalResult per case — never overwrites a past result, so accuracy
    over time stays inspectable, not just the latest number.
    """
    decision_fn = get_eval_scorer(agent_slug)
    if decision_fn is None:
        raise NoEvalScorerError(f"no eval scorer registered for '{agent_slug}'")

    cases = session.exec(
        select(EvalCase).where(col(EvalCase.agent_slug) == agent_slug)
    ).all()
    results = []
    for case in cases:
        actual = decision_fn(case.input)
        result = EvalResult(
            eval_case_id=case.id, actual=actual, passed=actual == case.expected
        )
        session.add(result)
        results.append(result)
    session.commit()
    for result in results:
        session.refresh(result)
    return results


def latest_eval_accuracy(session: Session, agent_slug: str) -> float | None:
    """Fraction passed, using each case's most recent result only — an
    old failure a later fix resolved shouldn't keep dragging the number
    down. None (not 0%) if the agent has no eval cases yet.
    """
    cases = session.exec(
        select(EvalCase).where(col(EvalCase.agent_slug) == agent_slug)
    ).all()
    if not cases:
        return None

    passed_count = 0
    scored_count = 0
    for case in cases:
        latest = session.exec(
            select(EvalResult)
            .where(col(EvalResult.eval_case_id) == case.id)
            .order_by(col(EvalResult.run_at).desc())
        ).first()
        if latest is None:
            continue
        scored_count += 1
        if latest.passed:
            passed_count += 1
    return passed_count / scored_count if scored_count else None
