from unittest.mock import patch

from sqlmodel import Session

from app.agents.florentino.extraction import OfferRequirements, extract_requirements
from app.agents.models import Agent, AgentRun
from app.agents.providers.base import StructuredResult


def _start_run(db: Session, agent: Agent) -> AgentRun:
    run = AgentRun(agent_id=agent.id, trigger="manual")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def test_extraction_is_public_and_validated_against_the_response_model(
    db: Session, florentino: Agent
) -> None:
    run = _start_run(db, florentino)
    fake = StructuredResult(
        data=OfferRequirements(required_skills=["Python", "SQL"], seniority="junior"),
        model="gemini-2.5-flash",
        input_tokens=50,
        output_tokens=20,
        latency_ms=400,
    )
    with patch(
        "app.agents.core.llm._hosted_provider.complete", return_value=fake
    ) as complete:
        result = extract_requirements(
            db, florentino, run, title="Data Scientist", description="Python, SQL."
        )

    assert result == OfferRequirements(
        required_skills=["Python", "SQL"], seniority="junior"
    )
    assert complete.call_args.kwargs["response_model"] is OfferRequirements


def test_an_unavailable_model_returns_none(db: Session, florentino: Agent) -> None:
    run = _start_run(db, florentino)
    with patch("app.agents.core.llm._hosted_provider.complete", return_value=None):
        result = extract_requirements(
            db, florentino, run, title="Data Scientist", description="Python, SQL."
        )

    assert result is None
