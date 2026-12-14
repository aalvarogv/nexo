from sqlmodel import Session

from app.agents.core.messaging import (
    fetch_unconsumed_messages,
    mark_consumed,
    publish_message,
)
from tests.utils.agent import create_test_agent


def test_publish_and_fetch_unconsumed_messages(db: Session) -> None:
    sender = create_test_agent(db)
    receiver = create_test_agent(db)
    other_receiver = create_test_agent(db)

    message = publish_message(db, sender, receiver, "test_event", {"foo": "bar"})

    assert message.from_agent_id == sender.id
    assert message.to_agent_id == receiver.id
    assert message.consumed_at is None

    unconsumed = fetch_unconsumed_messages(db, receiver)
    assert [m.id for m in unconsumed] == [message.id]
    assert unconsumed[0].payload == {"foo": "bar"}

    # Never delivered to a different agent, even one that exists.
    assert fetch_unconsumed_messages(db, other_receiver) == []


def test_fetch_unconsumed_messages_filters_by_event_type(db: Session) -> None:
    sender = create_test_agent(db)
    receiver = create_test_agent(db)
    publish_message(db, sender, receiver, "event_a", {})
    publish_message(db, sender, receiver, "event_b", {})

    assert len(fetch_unconsumed_messages(db, receiver, "event_a")) == 1
    assert len(fetch_unconsumed_messages(db, receiver, "event_b")) == 1
    assert len(fetch_unconsumed_messages(db, receiver)) == 2


def test_fetch_unconsumed_messages_returns_oldest_first(db: Session) -> None:
    sender = create_test_agent(db)
    receiver = create_test_agent(db)
    first = publish_message(db, sender, receiver, "test_event", {"n": 1})
    second = publish_message(db, sender, receiver, "test_event", {"n": 2})

    assert [m.id for m in fetch_unconsumed_messages(db, receiver)] == [
        first.id,
        second.id,
    ]


def test_an_event_with_several_receivers_is_published_once_per_receiver(
    db: Session,
) -> None:
    sender = create_test_agent(db)
    receiver_a = create_test_agent(db)
    receiver_b = create_test_agent(db)

    publish_message(db, sender, receiver_a, "trip_detected", {"city": "Lisbon"})
    publish_message(db, sender, receiver_b, "trip_detected", {"city": "Lisbon"})

    assert len(fetch_unconsumed_messages(db, receiver_a)) == 1
    assert len(fetch_unconsumed_messages(db, receiver_b)) == 1


def test_mark_consumed_removes_it_from_the_unconsumed_list(db: Session) -> None:
    sender = create_test_agent(db)
    receiver = create_test_agent(db)
    message = publish_message(db, sender, receiver, "test_event", {})

    mark_consumed(db, message)

    assert message.consumed_at is not None
    assert fetch_unconsumed_messages(db, receiver) == []
