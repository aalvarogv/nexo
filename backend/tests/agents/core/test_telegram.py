from unittest.mock import patch

import httpx
import pytest

from app.agents.core import telegram
from app.core.config import settings


@pytest.fixture
def configured_telegram():
    original_token, original_chat_id = (
        settings.TELEGRAM_BOT_TOKEN,
        settings.TELEGRAM_CHAT_ID,
    )
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_CHAT_ID = "12345"
    yield
    settings.TELEGRAM_BOT_TOKEN = original_token
    settings.TELEGRAM_CHAT_ID = original_chat_id


def test_not_configured_without_a_token_or_chat_id() -> None:
    settings.TELEGRAM_BOT_TOKEN = None
    settings.TELEGRAM_CHAT_ID = "12345"
    assert telegram.telegram_is_configured() is False

    settings.TELEGRAM_BOT_TOKEN = "test-token"
    settings.TELEGRAM_CHAT_ID = None
    assert telegram.telegram_is_configured() is False


def test_send_is_a_no_op_when_not_configured() -> None:
    settings.TELEGRAM_BOT_TOKEN = None
    settings.TELEGRAM_CHAT_ID = None
    with patch("httpx.post") as mock_post:
        sent = telegram.send_telegram_message("hello")
    assert sent is False
    mock_post.assert_not_called()


@pytest.mark.usefixtures("configured_telegram")
def test_send_posts_to_the_telegram_api() -> None:
    with patch("httpx.post") as mock_post:
        mock_post.return_value = httpx.Response(200, request=httpx.Request("POST", "x"))
        sent = telegram.send_telegram_message("hello there")

    assert sent is True
    mock_post.assert_called_once()
    _, kwargs = mock_post.call_args
    assert kwargs["json"] == {"chat_id": "12345", "text": "hello there"}
    assert "test-token" in mock_post.call_args.args[0]


@pytest.mark.usefixtures("configured_telegram")
def test_send_returns_false_and_never_raises_on_http_error() -> None:
    with patch("httpx.post", side_effect=httpx.ConnectError("boom")):
        sent = telegram.send_telegram_message("hello")
    assert sent is False
