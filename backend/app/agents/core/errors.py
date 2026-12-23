"""What an action failure may say outside the server logs.

A failed action's error ends up in `proposed_action.error`, in API
responses and on screen. A raw exception message can carry anything —
SQL text and bound parameters from a database error, or, for agents that
handle mail or calendars, personal data. So only errors an action raises
on purpose, to explain why it can't go ahead, keep their own message;
anything else is reduced to its type, with the full detail logged on the
server only.
"""

import logging
import traceback

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 255


class ActionPreconditionError(ValueError):
    """Raised by an action (inline or an approval executor) when the state
    it needs no longer holds — e.g. the agent it targets was resumed by
    hand. Its message is written for the owner and must not contain
    private data: it is stored and shown as-is.
    """


def public_error_message(error: BaseException) -> str:
    if isinstance(error, ActionPreconditionError):
        return str(error)[:MAX_ERROR_LENGTH]
    return f"{type(error).__name__} — see server logs"[:MAX_ERROR_LENGTH]


def redacted_traceback(error: BaseException) -> str:
    """Where it failed, without what it was handling: exception types and
    stack frames (file, line, function, source line) for the error and
    each chained cause — but no messages. A message is where runtime data
    lives: a DBAPIError's SQL and bound parameters, an httpx error's URL
    (which may carry a token), a parser error quoting mail text. Only an
    ActionPreconditionError keeps its message — it's written for the owner
    and shown on screen anyway.
    """
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        kind = f"{type(current).__module__}.{type(current).__qualname__}"
        detail = (
            f": {current}"
            if isinstance(current, ActionPreconditionError)
            else " (message redacted)"
        )
        parts.append("Traceback (most recent call last):\n")
        parts.extend(traceback.format_tb(current.__traceback__))
        parts.append(f"{kind}{detail}\n")
        current = current.__cause__ or current.__context__
        if current is not None:
            parts.append("\nCaused by / raised while handling:\n")
    return "".join(parts)


def log_action_failure(action_type: str, error: BaseException) -> None:
    """The server-side counterpart to `public_error_message`: enough to
    find the bug (types and stack), never the data (messages). No
    `exc_info` — the logging module would print the messages."""
    logger.error("Action %s failed\n%s", action_type, redacted_traceback(error))
