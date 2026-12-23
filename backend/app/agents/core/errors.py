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


def log_action_failure(action_type: str, error: BaseException) -> None:
    """Full detail, server-side only — the counterpart to
    `public_error_message`."""
    logger.error("Action %s failed", action_type, exc_info=error)
