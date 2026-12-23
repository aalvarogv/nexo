import pytest

from tests.utils.test_database import (
    UnsafeTestDatabaseError,
    assert_safe_test_database,
    derive_test_database_url,
)

DEV = "postgresql+psycopg://postgres:pw@localhost:5432/app"


def test_the_default_test_database_is_the_dev_name_plus_test() -> None:
    url = derive_test_database_url(DEV, None)
    assert url.endswith("/app_test")
    assert_safe_test_database(DEV, url)


def test_an_explicit_test_database_url_wins() -> None:
    explicit = "postgresql+psycopg://postgres:pw@localhost:5432/other_test"
    assert derive_test_database_url(DEV, explicit) == explicit


def test_the_dev_database_itself_is_refused() -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        assert_safe_test_database(DEV, DEV)


def test_a_database_not_named_test_is_refused() -> None:
    with pytest.raises(UnsafeTestDatabaseError, match="must end in '_test'"):
        assert_safe_test_database(
            DEV, "postgresql+psycopg://postgres:pw@localhost:5432/staging"
        )


def test_the_same_name_ending_in_test_is_refused_too() -> None:
    dev = "postgresql+psycopg://postgres:pw@localhost:5432/app_test"
    with pytest.raises(UnsafeTestDatabaseError, match="same database"):
        assert_safe_test_database(dev, dev)


def test_the_suite_is_connected_to_a_test_database(db: object) -> None:
    from sqlalchemy import text
    from sqlmodel import Session

    assert isinstance(db, Session)
    assert db.exec(text("SELECT current_database()")).one()[0].endswith("_test")  # type: ignore[call-overload]
