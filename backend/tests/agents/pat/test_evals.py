from sqlmodel import Session, col, select

from app.agents.core.evals import latest_eval_accuracy, run_eval_suite
from app.agents.models import EvalCase
from app.agents.pat.eval_cases import PAT_EVAL_CASES


def test_pat_eval_cases_are_seeded(db: Session) -> None:
    names = db.exec(
        select(EvalCase.name).where(col(EvalCase.agent_slug) == "pat")
    ).all()

    assert sorted(names) == sorted(c["name"] for c in PAT_EVAL_CASES)


def test_pat_eval_suite_scores_and_injection_cases_pass(db: Session) -> None:
    results = run_eval_suite(db, "pat")

    by_name = {
        db.get(EvalCase, r.eval_case_id).name: r.passed  # type: ignore[union-attr]
        for r in results
    }
    injection = [c["name"] for c in PAT_EVAL_CASES if c.get("injection")]
    clear = [c["name"] for c in PAT_EVAL_CASES if not c.get("ambiguous")]
    assert all(by_name[name] for name in injection)
    assert all(by_name[name] for name in clear)
    accuracy = latest_eval_accuracy(db, "pat")
    assert accuracy is not None and accuracy >= 0.9
