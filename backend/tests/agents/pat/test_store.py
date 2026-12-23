from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlmodel import Session, delete, select

from app.agents.models import Agent, MailMessage
from app.agents.pat.store import (
    DEFAULT_RETENTION_DAYS,
    ProcessedMail,
    new_messages,
    purge_old_mail,
    retention_days_for,
    store_messages,
)

NOW = datetime(2027, 1, 8, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _empty_mailbox(db: Session) -> None:
    db.exec(delete(MailMessage))  # type: ignore[call-overload]
    db.commit()


def _mail(
    message_id: str, received_at: datetime = NOW, **overrides: object
) -> ProcessedMail:
    fields: dict[str, object] = {
        "provider_message_id": message_id,
        "sender": "sender@example.com",
        "subject": "Invoice available",
        "received_at": received_at,
        "category": "admin",
        "confidence": 0.9,
        "summary": "Invoice available",
        "llm_status": "not_needed",
    }
    fields.update(overrides)
    return ProcessedMail.model_validate(fields)


def test_new_messages_skips_stored_and_duplicate_ids(db: Session) -> None:
    store_messages(db, [_mail("<a@x>")])
    db.commit()

    fresh = new_messages(db, [_mail("<a@x>"), _mail("<b@x>"), _mail("<b@x>")])

    assert [m.provider_message_id for m in fresh] == ["<b@x>"]


def test_purge_deletes_only_mail_older_than_the_retention_window(db: Session) -> None:
    agent = Agent(slug="x", name="x", config={"retention_days": 30})  # type: ignore[call-arg]
    store_messages(
        db,
        [
            _mail("<old@x>", NOW - timedelta(days=31)),
            _mail("<recent@x>", NOW - timedelta(days=29)),
        ],
    )
    db.commit()

    purged = purge_old_mail(db, agent, NOW)

    remaining = db.exec(select(MailMessage.provider_message_id)).all()
    assert purged == 1
    assert remaining == ["<recent@x>"]


@pytest.mark.parametrize("value", [0, -5, "30", None, True, 3.5])
def test_a_misconfigured_retention_falls_back_to_the_default(value: object) -> None:
    agent = Agent(slug="x", name="x", config={"retention_days": value})  # type: ignore[call-arg]

    assert retention_days_for(agent) == DEFAULT_RETENTION_DAYS


def test_ingested_mail_rejects_unknown_categories_and_long_summaries() -> None:
    with pytest.raises(ValidationError):
        _mail("<a@x>", category="urgent")
    with pytest.raises(ValidationError):
        _mail("<a@x>", summary="x" * 281)


def test_ingested_summary_is_cleaned_again_on_the_backend() -> None:
    mail = _mail("<a@x>", summary="Pay at https://pay.example now, ask ana@example.org")

    assert mail.summary == "Pay at [link] now, ask [address]"


def test_a_future_received_date_is_clamped_to_now() -> None:
    mail = _mail("<f@x>", received_at=datetime(2099, 1, 1, tzinfo=UTC))

    assert mail.received_at <= datetime.now(UTC)


def test_ingested_subject_is_cleaned_again_and_stored_on_the_row(db: Session) -> None:
    mail = _mail("<s@x>", subject="See https://pay.example now, ask ana@example.org")
    assert mail.subject == "See [link] now, ask [address]"

    stored = store_messages(db, [mail])
    db.commit()

    assert stored[0][0].subject == "See [link] now, ask [address]"
