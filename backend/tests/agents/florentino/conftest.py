from collections.abc import Generator

import pytest
from sqlmodel import Session, delete, select

from app.agents.core.llm import claim_next_llm_job
from app.agents.models import (
    Agent,
    AgentMessage,
    CandidateDocument,
    CompanyNewsItem,
    JobApplication,
    JobOffer,
)
from app.core.config import settings


@pytest.fixture(autouse=True)
def _drain_pending_llm_jobs(db: Session) -> None:
    """`db` is session-scoped (tests/conftest.py): without this, a job
    left pending by an earlier test would jump the queue ahead of the
    one a facts/cover-letter test claims for itself."""
    while claim_next_llm_job(db) is not None:
        pass


PROFILE = {
    "roles": ["data scientist", "data engineer", "bioinformatics"],
    "locations": ["Málaga", "Madrid"],
    "remote_ok": True,
    "keywords": ["python", "sql"],
    "seniority": "junior",
    "excluded_companies": [],
    "min_score": 50,
}


def _clear(db: Session) -> None:
    for table in (JobApplication, JobOffer, CompanyNewsItem, CandidateDocument):
        db.exec(delete(table))  # type: ignore[call-overload]
    db.commit()


@pytest.fixture
def florentino(db: Session, monkeypatch: pytest.MonkeyPatch) -> Generator[Agent]:
    for name in (
        "FLORENTINO_GREENHOUSE_BOARDS",
        "FLORENTINO_LEVER_COMPANIES",
        "ADZUNA_APP_ID",
    ):
        monkeypatch.setattr(settings, name, None)
    monkeypatch.setattr(settings, "FLORENTINO_NEWS_SOURCE", "mock")
    _clear(db)
    agent = db.exec(select(Agent).where(Agent.slug == "florentino")).one()
    db.exec(delete(AgentMessage).where(AgentMessage.to_agent_id == agent.id))  # type: ignore[call-overload]
    original_config = dict(agent.config)
    agent.status, agent.mode = "idle", "dry_run"
    agent.config = {"profile": PROFILE}
    db.add(agent)
    db.commit()
    db.refresh(agent)
    yield agent
    agent.status, agent.mode, agent.config = "idle", "dry_run", original_config
    db.add(agent)
    db.commit()
    _clear(db)


def live(db: Session, agent: Agent) -> None:
    agent.mode = "live"
    db.add(agent)
    db.commit()
