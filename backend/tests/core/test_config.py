import pytest

from app.core.config import Settings

STRONG_TOKEN = "t" * 32

# Every field Settings requires with no default — passed explicitly so
# these tests build a Settings instance from known values only, regardless
# of whatever the real local `.env` (never read here) happens to contain.
# Constructor kwargs are pydantic-settings' highest-priority source, ahead
# of the dotenv file, so this is deterministic either way.
_BASE_KWARGS: dict[str, object] = {
    "SECRET_KEY": "s" * 32,
    "PROJECT_NAME": "Nexo",
    "DATABASE_URL": "postgresql://postgres:x@localhost:5432/app_test",
    "FIRST_SUPERUSER": "admin@example.com",
    "FIRST_SUPERUSER_PASSWORD": "p" * 32,
}


@pytest.mark.parametrize("var_name", ["AGENT_SCHEDULER_TOKEN", "AGENT_WORKER_TOKEN"])
@pytest.mark.parametrize("value", [None, "changethis", "short"])
def test_a_weak_agent_token_is_refused_outside_development(
    var_name: str, value: str | None
) -> None:
    kwargs = {
        **_BASE_KWARGS,
        "FASTAPI_ENV": None,
        "AGENT_SCHEDULER_TOKEN": STRONG_TOKEN,
        "AGENT_WORKER_TOKEN": STRONG_TOKEN,
        var_name: value,
    }
    with pytest.raises(ValueError, match=var_name):
        Settings(**kwargs)  # type: ignore[arg-type]


def test_agent_tokens_are_accepted_outside_development_when_strong() -> None:
    Settings(
        **_BASE_KWARGS,  # type: ignore[arg-type]
        FASTAPI_ENV=None,
        AGENT_SCHEDULER_TOKEN=STRONG_TOKEN,
        AGENT_WORKER_TOKEN=STRONG_TOKEN,
    )  # must not raise


def test_agent_tokens_may_stay_default_in_development() -> None:
    Settings(
        **_BASE_KWARGS,  # type: ignore[arg-type]
        FASTAPI_ENV="development",
        AGENT_SCHEDULER_TOKEN="changethis",
        AGENT_WORKER_TOKEN="changethis",
    )  # must not raise
