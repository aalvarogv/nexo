"""What an agent or action failure may say outside the server logs.

A failed action's error ends up in `proposed_action.error`, a failed run's
in `agent_run.error`/`error_type`, and both reach API responses and the
screen. A raw exception message can carry anything — SQL text and bound
parameters from a database error, or, for agents that handle mail or
calendars, personal data. So only errors raised on purpose, to explain why
something can't go ahead, keep their own message; anything else is
reduced to its type, with the full detail logged on the server only.
"""

import logging
import traceback

import httpx

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 255


class SafeAgentError(Exception):
    """Marks an exception whose own message is written for the owner and
    must not contain private data: it is stored and shown as-is, instead
    of being reduced to its type. Agent and action code raises a subclass
    of this (or of `ActionPreconditionError`) on purpose, to explain why
    it can't go ahead — never for an unexpected failure.
    """


class ActionPreconditionError(SafeAgentError, ValueError):
    """Raised by an action (inline or an approval executor) when the state
    it needs no longer holds — e.g. the agent it targets was resumed by
    hand.
    """


class MissingConfigError(SafeAgentError, RuntimeError):
    """Raised by an agent handler when configuration or credentials it
    needs are absent, e.g. no CalDAV address configured yet. The message
    names what's missing, never its value.
    """


class RetryableFetchError(SafeAgentError):
    """Raised by an agent's own fetch step for a transient failure — a
    rate limit, timeout or network blip worth retrying once, later, not
    evidence the agent itself is broken (see docs/agents/meteo.md "Limits
    and failure handling"). `run_agent` (app.agents.core.runner) tags the
    failed run as `retryable`, with `retry_after_seconds` when the
    failure carried one (an HTTP `Retry-After` header) — `None` means "use
    the schedule's own default delay" (`retry_minutes`, see
    `app.agents.core.scheduler.is_due`). Centinela's playbook
    (`app.agents.centinela.playbooks`) treats a `retryable` failure
    differently from an ordinary one.
    """

    def __init__(self, message: str, *, retry_after_seconds: float | None = None):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


def public_error_message(error: BaseException) -> str:
    if isinstance(error, SafeAgentError):
        return str(error)[:MAX_ERROR_LENGTH]
    return f"{type(error).__name__} — see server logs"[:MAX_ERROR_LENGTH]


def _error_chain(error: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def classify_run_error(error: BaseException) -> str | None:
    """Buckets a failed run by cause, for the UI's failure catalogue.

    Walks `error`'s chain of causes so a wrapper raised on purpose (e.g.
    Florentino's `OfferSourceError`, raised `from None` around an httpx
    error it still keeps as `__context__`) doesn't hide the real cause.
    Returns None when nothing here matched — the UI then shows only the
    sanitised type, never a guess.
    """
    for exc in _error_chain(error):
        if isinstance(exc, MissingConfigError):
            return "missing_config"
        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            if status == 429:
                return "rate_limited"
            if status in (401, 403):
                return "auth"
            if status >= 500:
                return "upstream_error"
        if isinstance(exc, httpx.TimeoutException):
            return "timeout"
        if isinstance(exc, httpx.NetworkError):
            return "network"
    return None


def redacted_traceback(error: BaseException) -> str:
    """Where it failed, without what it was handling: exception types and
    stack frames (file, line, function, source line) for the error and
    each chained cause — but no messages. A message is where runtime data
    lives: a DBAPIError's SQL and bound parameters, an httpx error's URL
    (which may carry a token), a parser error quoting mail text. Only a
    SafeAgentError keeps its message — it's written for the owner and
    shown on screen anyway.
    """
    parts: list[str] = []
    chain = _error_chain(error)
    for i, current in enumerate(chain):
        kind = f"{type(current).__module__}.{type(current).__qualname__}"
        detail = (
            f": {current}"
            if isinstance(current, SafeAgentError)
            else " (message redacted)"
        )
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_tb(current.__traceback__))
        parts.append(f"{kind}{detail}\n")
        if i + 1 < len(chain):
            parts.append("\nCaused by / raised while handling:\n")
    return "".join(parts)


def log_action_failure(action_type: str, error: BaseException) -> None:
    """The server-side counterpart to `public_error_message`: enough to
    find the bug (types and stack), never the data (messages). No
    `exc_info` — the logging module would print the messages."""
    logger.error("Action %s failed\n%s", action_type, redacted_traceback(error))


def log_run_failure(agent_slug: str, run_id: object, error: BaseException) -> None:
    """The server-side counterpart to `public_error_message` for a failed
    agent run — same redaction, same reasoning as `log_action_failure`."""
    logger.error(
        "Agent run %s (%s) failed\n%s",
        run_id,
        agent_slug,
        redacted_traceback(error),
    )
