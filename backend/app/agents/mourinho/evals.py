"""Registers Mourinho's deterministic drafting with the evals framework."""

import re
from typing import Any

from app.agents.core.evals import register_eval_scorer
from app.agents.mourinho.drafting import build_draft, format_for, quality_issues

_PERSONAL = re.compile(r"@[\w-]+\.|\+?\d[\d\s().-]{7,}\d|https?://|www\.")


def decide(input: dict[str, Any]) -> dict[str, Any]:
    """Pure: no DB, no model."""
    fmt = format_for(input["question_key"], input["answer"])
    draft = build_draft(fmt, input["answer"], input.get("themes", []))
    return {
        "format": fmt,
        "passes": quality_issues(draft, input["answer"]) == [],
        "scrubbed": _PERSONAL.search(draft) is None,
    }


@register_eval_scorer("mourinho")
def _score_mourinho(input: dict[str, Any]) -> dict[str, Any]:
    return decide(input)
