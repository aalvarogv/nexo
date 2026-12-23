"""The backend suite's own database: derived, guarded, recreated per run.

Deliberately imports nothing that builds the app's engine
(`app.core.db`, `app.main`): tests/conftest.py uses this *before* those
are imported, so the engine is only ever created against the test
database.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]


class UnsafeTestDatabaseError(RuntimeError):
    """The test suite was about to run against a database that isn't a
    dedicated test one. Never skipped: the run must stop."""


def derive_test_database_url(dev_url: str, override: str | None) -> str:
    if override:
        return override
    url = make_url(dev_url)
    return url.set(database=f"{url.database}_test").render_as_string(
        hide_password=False
    )


def assert_safe_test_database(dev_url: str, test_url: str) -> None:
    dev, test = make_url(dev_url), make_url(test_url)
    if not (test.database or "").endswith("_test"):
        raise UnsafeTestDatabaseError(
            f"test database {test.database!r} must end in '_test'"
        )
    same_server = (dev.host, dev.port) == (test.host, test.port)
    if same_server and dev.database == test.database:
        raise UnsafeTestDatabaseError(
            "TEST_DATABASE_URL points at the same database as DATABASE_URL"
        )


def recreate_database(test_url: str) -> None:
    """Drops and recreates the test database from the server's
    maintenance database, then migrates it to head — every run starts
    from a schema built exactly the way production's is."""
    url = make_url(test_url)
    name = url.database
    assert name and name.endswith("_test")  # assert_safe_test_database ran first
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            # WITH (FORCE): a previous run's leftover connections (e.g. a
            # killed pytest) must not block the drop.
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "app" / "alembic"))
    # env.py reads settings.DATABASE_URL, which conftest has already
    # pointed at the test database.
    command.upgrade(config, "head")
