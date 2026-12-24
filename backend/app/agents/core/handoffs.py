"""Recent agent-to-agent hand-offs (architecture.md §13), grouped and
counted for the Agents control room — individual AgentMessage rows are an
internal mechanism (ADR 0009), never exposed one by one.
"""

from collections import Counter
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.agents.models import Agent, AgentHandoffPublic, AgentMessage
from app.models import get_datetime_utc


def build_recent_handoffs(
    session: Session,
    now: datetime | None = None,
    window: timedelta = timedelta(hours=24),
) -> list[AgentHandoffPublic]:
    now = now or get_datetime_utc()
    messages = session.exec(
        select(AgentMessage).where(col(AgentMessage.created_at) >= now - window)
    ).all()
    if not messages:
        return []

    agent_names = {a.id: a.name for a in session.exec(select(Agent)).all()}
    counts = Counter((m.from_agent_id, m.to_agent_id, m.event_type) for m in messages)
    handoffs = [
        AgentHandoffPublic(
            from_agent=agent_names[from_id],
            to_agent=agent_names[to_id],
            event_type=event_type,
            count=count,
        )
        for (from_id, to_id, event_type), count in counts.items()
    ]
    handoffs.sort(key=lambda h: h.count, reverse=True)
    return handoffs
