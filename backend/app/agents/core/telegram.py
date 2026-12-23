"""Outbound-only Telegram delivery (docs/decisions/0005-telegram-notifications.md).

Deliberately dumb: one function, one API call, no retries. A Telegram
outage or a missing/invalid token must never turn into an agent-run
failure, so every error is caught and logged, never raised.
"""

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 5


def telegram_is_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID)


def send_telegram_message(text: str) -> bool:
    """Best-effort send. Returns whether it actually went out — callers
    that only care about delivery as a side effect can ignore the result.
    """
    if not telegram_is_configured():
        return False

    url = f"{TELEGRAM_API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        response = httpx.post(
            url,
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        # No exc_info: httpx errors embed the request URL, which carries the
        # bot token — a traceback here would write the secret to the logs.
        status = (
            error.response.status_code
            if isinstance(error, httpx.HTTPStatusError)
            else None
        )
        logger.warning(
            "Failed to deliver a Telegram notification (%s, status=%s)",
            type(error).__name__,
            status,
        )
        return False
    return True
