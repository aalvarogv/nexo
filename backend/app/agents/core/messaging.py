"""Agent-to-agent messaging.

Deliberately not a generic pub/sub broker with dynamic subscriptions: who
sends which event to whom is fixed in code (see the interaction map,
docs/agents/architecture.md §13), not configurable data. A call here
targets exactly one receiving agent; an event with several receivers
(e.g. Pat's "booking/trip" -> Casio *and* Meteo) is published once per
receiver, not broadcast. See docs/decisions/0009-agent-messaging.md.
"""

from datetime import datetime
from typing import Any

from sqlmodel import Session, col, select

from app.agents.models import Agent, AgentMessage
from app.models import get_datetime_utc


def publish_message(
    session: Session,
    from_agent: Agent,
    to_agent: Agent,
    event_type: str,
    payload: dict[str, Any],
) -> AgentMessage:
    message = AgentMessage(
        from_agent_id=from_agent.id,
        to_agent_id=to_agent.id,
        event_type=event_type,
        payload=payload,
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def fetch_unconsumed_messages(
    session: Session, agent: Agent, event_type: str | None = None
) -> list[AgentMessage]:
    """Oldest first, so a receiver that processes messages one at a time
    (rather than all at once) still handles them in publish order.
    """
    statement = (
        select(AgentMessage)
        .where(
            AgentMessage.to_agent_id == agent.id,
            col(AgentMessage.consumed_at).is_(None),
        )
        .order_by(col(AgentMessage.created_at))
    )
    if event_type is not None:
        statement = statement.where(AgentMessage.event_type == event_type)
    return list(session.exec(statement).all())


def mark_consumed(
    session: Session, message: AgentMessage, now: datetime | None = None
) -> None:
    message.consumed_at = now or get_datetime_utc()
    session.add(message)
    session.commit()
