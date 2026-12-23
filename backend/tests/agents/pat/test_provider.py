from datetime import UTC, date, datetime

from app.agents.pat import classify
from app.agents.pat.provider import MockMailProvider


def test_mock_mailbox_is_stable_within_a_day_and_new_the_next() -> None:
    provider = MockMailProvider()
    day = datetime(2027, 1, 8, tzinfo=UTC)

    first = provider.fetch_new_messages(day)
    again = provider.fetch_new_messages(day)
    tomorrow = provider.messages_for_day(date(2027, 1, 9))

    assert [m.provider_message_id for m in first] == [
        m.provider_message_id for m in again
    ]
    assert {m.provider_message_id for m in first}.isdisjoint(
        m.provider_message_id for m in tomorrow
    )


def test_mock_mailbox_covers_the_categories() -> None:
    messages = MockMailProvider().messages_for_day(date(2027, 1, 8))
    categories = {classify.classify(m.sender, m.subject, m.body)[0] for m in messages}

    assert {"admin", "promotions", "jobs", "scheduling", "travel"} <= categories
