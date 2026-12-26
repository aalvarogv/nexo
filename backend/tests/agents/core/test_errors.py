"""Action failures are logged without the data they were handling."""

import logging

import httpx
import pytest
from sqlalchemy import text
from sqlmodel import Session

from app.agents.core.errors import (
    ActionPreconditionError,
    MissingConfigError,
    classify_run_error,
    log_action_failure,
    redacted_traceback,
)

FAKE_ADDRESS = "maria.lopez@example.com"
FAKE_TOKEN = "tok_fake_0123456789"


def _send_reply() -> None:
    raise RuntimeError(
        f"POST https://api.example.com/send?key={FAKE_TOKEN} for {FAKE_ADDRESS}"
    )


def _run_action() -> None:
    try:
        _send_reply()
    except RuntimeError as error:
        raise ValueError(f"could not reply to {FAKE_ADDRESS}") from error


def test_the_failure_log_keeps_the_stack_but_drops_every_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(ValueError) as raised:
        _run_action()

    with caplog.at_level(logging.ERROR, logger="app.agents.core.errors"):
        log_action_failure("test_send_reply", raised.value)

    logged = caplog.text
    assert FAKE_ADDRESS not in logged
    assert FAKE_TOKEN not in logged
    # Still enough to find the bug: both types, chained, and where.
    assert "builtins.ValueError (message redacted)" in logged
    assert "builtins.RuntimeError (message redacted)" in logged
    assert "_send_reply" in logged and "_run_action" in logged
    assert "test_send_reply" in logged


def test_a_precondition_error_keeps_its_owner_facing_message() -> None:
    error = ActionPreconditionError("the target was resumed by hand")
    assert "the target was resumed by hand" in redacted_traceback(error)


@pytest.mark.parametrize(
    ("make_error", "expected"),
    [
        (
            lambda: MissingConfigError("no CalDAV address configured yet"),
            "missing_config",
        ),
        (lambda: _http_status_error(429), "rate_limited"),
        (lambda: _http_status_error(401), "auth"),
        (lambda: _http_status_error(503), "upstream_error"),
        (lambda: httpx.ReadTimeout("timed out"), "timeout"),
        (lambda: httpx.ConnectError("refused"), "network"),
        (lambda: RuntimeError("something else"), None),
    ],
)
def test_classify_run_error_buckets_known_causes(make_error, expected) -> None:
    assert classify_run_error(make_error()) == expected


def test_classify_run_error_walks_a_wrapper_to_its_cause() -> None:
    try:
        raise _http_status_error(429)
    except httpx.HTTPStatusError as cause:
        wrapper = ValueError("source failed")
        wrapper.__cause__ = cause

    assert classify_run_error(wrapper) == "rate_limited"


def _http_status_error(status_code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://example.com")
    response = httpx.Response(status_code, request=request)
    return httpx.HTTPStatusError("failed", request=request, response=response)


def test_sql_errors_hide_parameters_and_their_log_drops_the_rest(
    db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(Exception) as raised:
        db.exec(text("SELECT CAST(:value AS integer)"), params={"value": FAKE_ADDRESS})  # type: ignore[call-overload]
    db.rollback()

    # hide_parameters drops SQLAlchemy's parameter list...
    assert "[SQL parameters hidden due to hide_parameters=True]" in str(raised.value)
    # ...but Postgres's own message can still quote the value — which is
    # why the failure log never includes messages at all.
    with caplog.at_level(logging.ERROR, logger="app.agents.core.errors"):
        log_action_failure("test_sql_failure", raised.value)
    assert FAKE_ADDRESS not in caplog.text
    assert "(message redacted)" in caplog.text
