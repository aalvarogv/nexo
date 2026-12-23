"""Registers Florentino's deterministic decisions with the evals framework
(see app.agents.core.evals and eval_cases.py)."""

from datetime import datetime, timedelta
from typing import Any

from app.agents.core.evals import register_eval_scorer
from app.agents.florentino import status as status_rules
from app.agents.florentino.eval_cases import NOW
from app.agents.florentino.matching import Profile, match_offer
from app.agents.florentino.news import Article, build_points


def _band(score: int) -> str:
    return "high" if score >= 70 else "mid" if score >= 40 else "low"


def decide(input: dict[str, Any]) -> dict[str, Any]:
    """Pure: no DB, no network, no model."""
    kind = input["kind"]
    if kind == "match":
        offer = input["offer"]
        match = match_offer(
            title=offer["title"],
            company=offer["company"],
            location=offer.get("location"),
            remote=offer.get("remote", False),
            description=offer["description"],
            profile=Profile.from_config({"profile": input["profile"]}),
            cv_text=input.get("cv", ""),
        )
        return {"passes": match.passes, "band": _band(match.score)}
    if kind == "status":
        new = status_rules.infer_status(input["summary"])
        ok = (
            new is not None
            and status_rules.domain_matches(input["sender"], input["company_domain"])
            and status_rules.is_forward_move(input["current"], new)
        )
        return {"status": new if ok else None}
    if kind == "news":
        now = datetime.fromisoformat(NOW)
        articles = [
            Article(
                title=a["title"],
                url=a["url"],
                published_at=now - timedelta(days=a["days_ago"]),
                text=a.get("text", ""),
            )
            for a in input["articles"]
        ]
        points = build_points(
            articles,
            input["company"],
            domain=input.get("domain"),
            context=input.get("context", []),
            now=now,
        )
        return {"categories": sorted(p.category for p in points)}
    raise ValueError(f"unknown eval kind: {kind}")


@register_eval_scorer("florentino")
def _score_florentino(input: dict[str, Any]) -> dict[str, Any]:
    return decide(input)
