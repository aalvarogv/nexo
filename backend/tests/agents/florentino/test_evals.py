from app.agents.florentino.eval_cases import FLORENTINO_EVAL_CASES
from app.agents.florentino.evals import decide


def test_eval_set_size_and_coverage() -> None:
    kinds = {c["input"]["kind"] for c in FLORENTINO_EVAL_CASES}

    assert 20 <= len(FLORENTINO_EVAL_CASES) <= 30
    assert kinds == {"match", "status", "news"}
    assert any("ambiguous" in c["name"] for c in FLORENTINO_EVAL_CASES)
    assert sum("injection" in c["name"] for c in FLORENTINO_EVAL_CASES) >= 3


def test_every_eval_case_passes_deterministically() -> None:
    failures = [
        c["name"] for c in FLORENTINO_EVAL_CASES if decide(c["input"]) != c["expected"]
    ]

    assert failures == []
