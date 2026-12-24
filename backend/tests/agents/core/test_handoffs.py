from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.handoffs import build_recent_handoffs
from app.agents.core.messaging import publish_message
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def _now() -> datetime:
    return datetime(2026, 12, 24, 12, 0, tzinfo=MADRID)


# The `db` fixture is session-scoped (see conftest.py) — earlier tests'
# AgentMessage rows stay in the database, so every assertion below filters
# the result down to the specific, randomly-named agents this test itself
# created rather than asserting on the whole list.


def test_a_pair_with_no_messages_does_not_appear(db: Session) -> None:
    pat = create_test_agent(db)
    florentino = create_test_agent(db)

    handoffs = build_recent_handoffs(db, now=_now())

    assert not any(
        h.from_agent == pat.name and h.to_agent == florentino.name for h in handoffs
    )


def test_groups_and_counts_messages_by_sender_receiver_and_event_type(
    db: Session,
) -> None:
    pat = create_test_agent(db)
    florentino = create_test_agent(db)
    publish_message(db, pat, florentino, "job_mail", {"sender": "a@example.com"})
    publish_message(db, pat, florentino, "job_mail", {"sender": "b@example.com"})
    publish_message(db, pat, florentino, "meeting", {"sender": "c@example.com"})

    handoffs = build_recent_handoffs(db, now=_now())

    job_mail = next(
        h
        for h in handoffs
        if h.from_agent == pat.name
        and h.to_agent == florentino.name
        and h.event_type == "job_mail"
    )
    meeting = next(
        h
        for h in handoffs
        if h.from_agent == pat.name
        and h.to_agent == florentino.name
        and h.event_type == "meeting"
    )
    assert job_mail.count == 2
    assert meeting.count == 1


def test_excludes_messages_older_than_the_window(db: Session) -> None:
    pat = create_test_agent(db)
    florentino = create_test_agent(db)
    message = publish_message(db, pat, florentino, "job_mail", {})
    message.created_at = _now() - timedelta(hours=25)
    db.add(message)
    db.commit()

    handoffs = build_recent_handoffs(db, now=_now())

    assert not any(
        h.from_agent == pat.name and h.to_agent == florentino.name for h in handoffs
    )


def test_sorts_by_count_descending(db: Session) -> None:
    pat = create_test_agent(db)
    florentino = create_test_agent(db)
    mourinho = create_test_agent(db)
    publish_message(db, pat, florentino, "job_mail", {})
    for _ in range(3):
        publish_message(db, florentino, mourinho, "target_roles", {})

    handoffs = build_recent_handoffs(db, now=_now())

    index_of_three = next(
        i for i, h in enumerate(handoffs) if h.from_agent == florentino.name
    )
    index_of_one = next(i for i, h in enumerate(handoffs) if h.from_agent == pat.name)
    assert index_of_three < index_of_one
