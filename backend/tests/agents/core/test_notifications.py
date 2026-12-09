from datetime import datetime
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.agents.core.notifications import is_quiet_hour, should_deliver_now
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
