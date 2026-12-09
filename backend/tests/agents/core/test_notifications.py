import uuid
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.notifications import deliver, is_quiet_hour, should_deliver_now
from app.agents.models import Notification
from tests.utils.agent import create_test_agent

MADRID = ZoneInfo("Europe/Madrid")


def test_default_policy_is_immediate_and_never_quiet(db: Session) -> None:
    agent = create_test_agent(db)
    now = datetime(2026, 12, 9, 14, 0, tzinfo=MADRID)

    assert is_quiet_hour(agent, now) is False
    assert should_deliver_now(agent, now) is True


def test_digest_mode_never_delivers_immediately(db: Session) -> None:
    agent = create_test_agent(db, config={"notifications": {"mode": "digest"}})
    now = datetime(2026, 12, 9, 14, 0, tzinfo=MADRID)

    assert should_deliver_now(agent, now) is False


def test_quiet_hours_blocks_delivery_within_range(db: Session) -> None:
    agent = create_test_agent(
        db,
        config={
            "notifications": {
                "mode": "immediate",
                "quiet_hours": {"start": "22:00", "end": "08:00"},
            }
        },
    )

    assert is_quiet_hour(agent, datetime(2026, 12, 9, 23, 0, tzinfo=MADRID)) is True
    assert is_quiet_hour(agent, datetime(2026, 12, 10, 3, 0, tzinfo=MADRID)) is True
    assert (
        should_deliver_now(agent, datetime(2026, 12, 9, 23, 0, tzinfo=MADRID)) is False
    )


def test_quiet_hours_allows_delivery_outside_range(db: Session) -> None:
    agent = create_test_agent(
        db,
        config={
            "notifications": {
                "mode": "immediate",
                "quiet_hours": {"start": "22:00", "end": "08:00"},
            }
        },
    )

    assert is_quiet_hour(agent, datetime(2026, 12, 9, 14, 0, tzinfo=MADRID)) is False
    assert (
        should_deliver_now(agent, datetime(2026, 12, 9, 14, 0, tzinfo=MADRID)) is True
    )


def test_quiet_hours_respects_agent_own_timezone(db: Session) -> None:
    agent = create_test_agent(
        db,
        config={
            "notifications": {
                "mode": "immediate",
                "quiet_hours": {"start": "22:00", "end": "08:00"},
            }
        },
        schedule={"timezone": "America/New_York"},
    )
    # 23:00 in Madrid is 17:00 in New York on the same day — not quiet there.
    now_in_madrid_evening = datetime(2026, 12, 9, 23, 0, tzinfo=MADRID)

    assert is_quiet_hour(agent, now_in_madrid_evening) is False


def test_deliver_echoes_to_telegram_when_sent_now() -> None:
    notification = Notification(
        agent_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        title="Centinela: notify_stalled_agents",
        body="Meteo has gone quiet.",
        sent_at=datetime(2026, 12, 9, 9, 30, tzinfo=MADRID),
    )

    with patch("app.agents.core.notifications.send_telegram_message") as mock_send:
        deliver(notification)

    mock_send.assert_called_once_with(
        "Centinela: notify_stalled_agents\n\nMeteo has gone quiet."
    )


def test_deliver_is_a_no_op_for_a_queued_digest_notification() -> None:
    notification = Notification(
        agent_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        title="Title",
        body="Body",
        sent_at=None,
    )

    with patch("app.agents.core.notifications.send_telegram_message") as mock_send:
        deliver(notification)

    mock_send.assert_not_called()
