import pytest
from sqlmodel import Session

from app.agents.core.evals import (
    DuplicateEvalScorerError,
    NoEvalScorerError,
    get_eval_scorer,
    latest_eval_accuracy,
    register_eval_scorer,
    run_eval_suite,
)
from app.agents.models import EvalCase
from tests.utils.utils import random_lower_string


def _seed_case(
    db: Session, agent_slug: str, *, input: dict, expected: dict
) -> EvalCase:
    case = EvalCase(agent_slug=agent_slug, name="case", input=input, expected=expected)
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


def test_register_and_get_eval_scorer() -> None:
    slug = random_lower_string()

    @register_eval_scorer(slug)
    def _decide(input: dict) -> dict:
        return {"action": input["symptom"]}

    assert get_eval_scorer(slug) is _decide


def test_registering_the_same_slug_twice_raises() -> None:
    slug = random_lower_string()

    @register_eval_scorer(slug)
    def _first(_input: dict) -> dict:
        return {}

    with pytest.raises(DuplicateEvalScorerError):

        @register_eval_scorer(slug)
        def _second(_input: dict) -> dict:
            return {}


def test_run_eval_suite_raises_without_a_registered_scorer(db: Session) -> None:
    with pytest.raises(NoEvalScorerError):
        run_eval_suite(db, random_lower_string())


def test_run_eval_suite_scores_every_case(db: Session) -> None:
    slug = random_lower_string()
    register_eval_scorer(slug)(lambda input: {"action": input["symptom"]})
    _seed_case(db, slug, input={"symptom": "stalled"}, expected={"action": "stalled"})
    _seed_case(db, slug, input={"symptom": "ok"}, expected={"action": "wrong"})

    results = run_eval_suite(db, slug)

    assert len(results) == 2
    assert sum(1 for r in results if r.passed) == 1
    assert sum(1 for r in results if not r.passed) == 1


def test_latest_eval_accuracy_is_none_without_any_cases(db: Session) -> None:
    assert latest_eval_accuracy(db, random_lower_string()) is None


def test_latest_eval_accuracy_is_none_when_cases_exist_but_were_never_run(
    db: Session,
) -> None:
    slug = random_lower_string()
    _seed_case(db, slug, input={"symptom": "x"}, expected={"action": "x"})
    assert latest_eval_accuracy(db, slug) is None


def test_latest_eval_accuracy_reflects_the_most_recent_run_only(db: Session) -> None:
    slug = random_lower_string()
    case = _seed_case(
        db, slug, input={"symptom": "stalled"}, expected={"action": "stalled"}
    )
    register_eval_scorer(slug)(lambda input: {"action": "wrong"})
    run_eval_suite(db, case.agent_slug)
    assert latest_eval_accuracy(db, slug) == 0.0

    # A later run that now matches should move accuracy to 1.0, not blend
    # with the earlier failing run.
    case.expected = {"action": "wrong"}
    db.add(case)
    db.commit()
    run_eval_suite(db, slug)
    assert latest_eval_accuracy(db, slug) == 1.0
