import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    HttpUrl,
    PostgresDsn,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    FASTAPI_ENV: Literal["development"] | None = None

    # Agents platform scheduling (see docs/decisions/0003-meteo-scheduling.md).
    # Local-only in-process scheduler; left False in production, where
    # GitHub Actions triggers scheduled agent runs over HTTP instead.
    ENABLE_AGENT_SCHEDULER: bool = False
    # Static token the GitHub Actions scheduled workflow presents to trigger
    # agent runs. Required in production; unset means that endpoint is
    # unusable (never falls back to an open/unauthenticated state).
    AGENT_SCHEDULER_TOKEN: str | None = None
    # Static token the local Ollama worker presents to claim/complete LlmJob
    # rows (docs/decisions/0011-local-llm-worker.md). Same "unset means
    # unusable" rule as AGENT_SCHEDULER_TOKEN above.
    AGENT_WORKER_TOKEN: str | None = None
    # Hours the oldest pending private LlmJob or approved-but-unsaved Pat
    # draft may wait before Centinela calls the local worker offline (see
    # app.agents.core.llm.check_local_worker_health, docs/agents/centinela.md).
    LOCAL_WORKER_OFFLINE_HOURS: int = 18
    # Static token the owner's iOS Shortcut sends to POST /health/ingest
    # (docs/decisions/0017-apple-health-ingestion.md). Unset means the
    # endpoint refuses everything: ingestion is off by default.
    HEALTH_INGEST_TOKEN: str | None = None
    # Free-tier hosted provider for public-sensitivity LLM calls only
    # (docs/decisions/0010-llm-provider-strategy.md). Unset means the
    # hosted path silently returns no result, same fail-safe as above.
    GEMINI_API_KEY: str | None = None

    # Where Pat's mail comes from (docs/decisions/0015-pat-gmail-imap-local-worker.md).
    # "mock": a synthetic mailbox read in-process (the default, and the only
    # option in tests). "worker": real mail arrives only from the owner's
    # local worker over the ingest endpoint; Pat's scheduled run then only
    # does maintenance. The Gmail credential is never a backend setting.
    PAT_MAIL_SOURCE: Literal["mock", "worker"] = "mock"

    # Florentino's sources (docs/decisions/0016-florentino-sources.md). All
    # off by default: with none set, Florentino reads a synthetic mock.
    # Comma-separated company slugs of public Greenhouse/Lever job boards.
    FLORENTINO_GREENHOUSE_BOARDS: str | None = None
    FLORENTINO_LEVER_COMPANIES: str | None = None
    # Adzuna's free key; its terms describe the free tier as for evaluation.
    ADZUNA_APP_ID: str | None = None
    ADZUNA_APP_KEY: str | None = None
    FLORENTINO_ADZUNA_WHERE: str | None = None
    # "mock" or "gdelt" — GDELT needs no key and its terms (ADR 0016) allow
    # this use, so it's the default; "mock" is for tests and local dev
    # without network.
    FLORENTINO_NEWS_SOURCE: Literal["mock", "gdelt"] = "gdelt"

    # The owner's public GitHub username, whose public events feed Mourinho
    # (and later Lisa). No token: GitHub's public events API is keyless and
    # read-only. Empty disables it; the agent reads a synthetic mock instead.
    GITHUB_ACTIVITY_USERNAME: str | None = None

    # Telegram notification channel (see docs/decisions/0005-telegram-notifications.md).
    # Optional: notifications still work in-app with either unset, they just
    # never get echoed to Telegram. Owner-only, single chat — not a bot
    # serving multiple users.
    TELEGRAM_BOT_TOKEN: str | None = None
    TELEGRAM_CHAT_ID: str | None = None

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    DATABASE_URL: PostgresDsn
    # Where the backend test suite runs (tests/conftest.py drops and
    # recreates it every run). Unset: DATABASE_URL's database name + "_test".
    # Must end in "_test" and differ from DATABASE_URL — enforced.
    TEST_DATABASE_URL: PostgresDsn | None = None

    @field_validator("DATABASE_URL", "TEST_DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: str | PostgresDsn | None) -> str | None:
        if value is None or value == "":
            return None
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+psycopg://", 1)
        return database_url

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host["password"])
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self

    @model_validator(mode="after")
    def _health_token_is_strong(self) -> Self:
        # The Shortcut's token guards an internet-facing write endpoint with
        # no lockout: a short or placeholder value would be guessable.
        token = self.HEALTH_INGEST_TOKEN
        if token is not None and (len(token) < 32 or token == "changethis"):
            raise ValueError(
                "HEALTH_INGEST_TOKEN must be at least 32 random characters "
                "(or unset to disable Apple Health ingestion)"
            )
        return self

    @model_validator(mode="after")
    def _agent_tokens_are_set_outside_development(self) -> Self:
        # Unlike HEALTH_INGEST_TOKEN (an optional feature, off when unset),
        # these two guard endpoints the platform actually depends on in
        # production (the GitHub Actions scheduler trigger, the local LLM
        # worker's job queue) — `verify_scheduler_token`/`verify_worker_token`
        # already treat an unset token as "endpoint unusable", but that fails
        # silently (a 403 on every call, easy to deploy and never notice).
        # Outside local development, fail at startup instead, the same way
        # SECRET_KEY already does.
        if self.FASTAPI_ENV == "development":
            return self
        for var_name, token in (
            ("AGENT_SCHEDULER_TOKEN", self.AGENT_SCHEDULER_TOKEN),
            ("AGENT_WORKER_TOKEN", self.AGENT_WORKER_TOKEN),
        ):
            if not token or token == "changethis" or len(token) < 32:
                raise ValueError(
                    f"{var_name} must be set to a real secret (not unset or "
                    '"changethis"), at least 32 random characters, outside '
                    "local development (FASTAPI_ENV=development)"
                )
        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]
