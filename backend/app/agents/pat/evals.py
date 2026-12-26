"""Registers Pat's deterministic decision with the evals framework and
keeps its synthetic cases in the database (see app.agents.core.evals)."""

from datetime import datetime
from typing import Any

from app.agents.core.evals import register_eval_scorer
from app.agents.pat import classify
from app.agents.pat.eval_cases import RECEIVED_AT


def decide(input: dict[str, Any]) -> dict[str, Any]:
    """Pure: no DB, no model. What the deterministic pipeline concludes."""
    analysis = classify.analyse(
        input["sender"],
        input["subject"],
        input["body"],
        datetime.fromisoformat(input.get("received_at", RECEIVED_AT)),
        frozenset(input.get("important_senders", [])),
    )
    return {
        "category": analysis.category,
        "dates": classify.date_values(analysis.dates),
    }


@register_eval_scorer("pat")
def _score_pat(input: dict[str, Any]) -> dict[str, Any]:
    return decide(input)
