"""Pat's mail worker lives outside the backend package (ADR 0015); loaded
by path. No real IMAP, Ollama or backend: everything is faked."""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest

WORKER_PATH = Path(__file__).resolve().parents[3] / "worker" / "pat_mail_worker.py"
BODY = "Could you send me the figures? SECRET-BODY-MARKER"


@pytest.fixture(scope="module")
def worker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pat_mail_worker", WORKER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


class FakeBackend:
    def __init__(self, known: set[str] | None = None) -> None:
        self.known = known or set()
        self.ingested: list[list[dict[str, Any]]] = []

    def important_senders(self) -> frozenset[str]:
        return frozenset()

    def known_ids(self, ids: list[str]) -> set[str]:
        return {i for i in ids if i in self.known}

    def ingest(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        self.ingested.append(items)
        return {"output": {"stored": len(items)}}


def _reader_factory(messages: list[Any]) -> Any:
    class Reader:
        def __enter__(self) -> Reader:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def fetch_since(self, _since: Any, _limit: int) -> list[Any]:
            return messages

    return Reader


def _message(worker: ModuleType, message_id: str, subject: str = "Chapter 2") -> Any:
    return worker.imap.ImapMessage(
        message_id=message_id,
        sender="Lucía <lucia@example.org>",
        subject=subject,
        body=BODY,
        received_at=datetime(2027, 1, 8, 9, tzinfo=UTC),
        reply_to="lucia@example.org",
    )


def test_only_reduced_fields_leave_the_machine(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker, "ask_local_model", lambda *_a, **_k: (None, "timeout"))
    backend = FakeBackend()

    counts = worker.run_cycle(backend, _reader_factory([_message(worker, "<a@x>")]))

    item = backend.ingested[0][0]
    assert counts["stored"] == 1
    assert set(item) - {"draft_reply"} == {
        "provider_message_id",
        "sender",
        "subject",
        "received_at",
        "category",
        "confidence",
        "summary",
        "dates",
        "tasks",
        "llm_status",
    }
    assert "SECRET-BODY-MARKER" not in item["summary"]
    assert "SECRET-BODY-MARKER" not in item["subject"]
    assert item["sender"] == "lucia@example.org"
    assert item["subject"] == "Chapter 2"


def test_known_messages_are_skipped_before_any_model_call(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        worker,
        "ask_local_model",
        lambda prompt, *_a: (calls.append(prompt), (None, "x"))[1],
    )
    backend = FakeBackend(known={"<a@x>"})

    counts = worker.run_cycle(backend, _reader_factory([_message(worker, "<a@x>")]))

    assert counts == {"read": 1, "new": 0, "reviewed": 0, "stored": 0}
    assert calls == [] and backend.ingested == []


def test_low_confidence_mail_uses_the_model_and_keeps_rule_dates(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = {
        "category": "important",
        "confidence": 0.9,
        "summary": "Asks for figures",
        "dates": ["2030-01-01"],
        "tasks": [],
    }
    monkeypatch.setattr(worker, "ask_local_model", lambda *_a, **_k: (answer, None))

    analysis, status, latency_ms = worker.analyse_message(
        "x@example.org",
        "Hi",
        "Any news? Meet on 2027-01-20.",
        datetime(2027, 1, 8, tzinfo=UTC),
        frozenset(),
    )

    assert status == "done"
    assert analysis.category == "important"
    # the model's invented date is dropped
    assert worker.classify.date_values(analysis.dates) == ["2027-01-20"]
    assert latency_ms >= 0


def test_an_off_contract_model_answer_keeps_the_deterministic_result(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        worker, "ask_local_model", lambda *_a, **_k: ({"category": "urgent"}, None)
    )

    analysis, status, _latency_ms = worker.analyse_message(
        "x@example.org",
        "Following up",
        "Just checking in.",
        datetime(2027, 1, 8, tzinfo=UTC),
        frozenset(),
    )

    assert status == "failed"
    assert analysis.category == "other"


def test_confident_mail_never_reaches_the_model(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fail(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("model called")

    monkeypatch.setattr(worker, "ask_local_model", _fail)

    _, status, latency_ms = worker.analyse_message(
        "Shop <newsletter@shop-example.com>",
        "Weekend sale: 50% descuento",
        "Unsubscribe here.",
        datetime(2027, 1, 8, tzinfo=UTC),
        frozenset(),
    )

    assert status == "not_needed"
    assert latency_ms == 0


class DraftBackend:
    def __init__(self, drafts: list[dict[str, Any]]) -> None:
        self.drafts = drafts
        self.reports: list[tuple[str, bool]] = []

    def approved_drafts(self) -> list[dict[str, Any]]:
        return self.drafts

    def report_draft(self, mail_message_id: str, *, saved: bool) -> None:
        self.reports.append((mail_message_id, saved))


def test_approved_drafts_are_appended_as_replies_and_reported(
    worker: ModuleType,
) -> None:
    original = _message(worker, "<orig@x>")
    appended: list[dict[str, Any]] = []

    class Reader:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def find_by_message_id(self, message_id: str) -> Any:
            return original if message_id == "<orig@x>" else None

        def draft_exists(self, _in_reply_to: str) -> bool:
            return False

        def append_draft(self, **kwargs: Any) -> None:
            appended.append(kwargs)

    backend = DraftBackend(
        [
            {
                "mail_message_id": "1",
                "provider_message_id": "<orig@x>",
                "draft_body": "Hi",
            },
            {
                "mail_message_id": "2",
                "provider_message_id": "<gone@x>",
                "draft_body": "Hi",
            },
        ]
    )

    written = worker.write_approved_drafts(backend, Reader)

    assert written == 1
    assert appended == [
        {
            "to": "lucia@example.org",
            "subject": "Chapter 2",
            "body": "Hi",
            "in_reply_to": "<orig@x>",
        }
    ]
    assert backend.reports == [("1", True), ("2", False)]


def test_bulk_mail_never_gets_a_draft(worker: ModuleType) -> None:
    message = _message(worker, "<b@x>")
    message.sender = "Shop <newsletter@shop-example.com>"
    analysis = worker.classify.MailAnalysis(
        "important", 0.9, "s", [], ["Could you buy?"]
    )

    assert worker.draft_for(message, analysis, model=None) is None


def test_a_failed_model_draft_falls_back_to_the_template(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker, "ask_local_model", lambda *_a, **_k: (None, "timeout"))
    message = _message(worker, "<q@x>")
    analysis = worker.classify.MailAnalysis(
        "important", 0.9, "s", [], ["Could you send?"]
    )

    draft = worker.draft_for(message, analysis)

    assert draft == worker.classify.template_reply(message.body)


def test_one_failing_draft_does_not_stop_the_others(worker: ModuleType) -> None:
    original = _message(worker, "<ok@x>")

    class Reader:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def find_by_message_id(self, message_id: str) -> Any:
            if message_id == "<bad@x>":
                raise UnicodeEncodeError("ascii", "é", 0, 1, "hostile id")
            return original

        def draft_exists(self, _in_reply_to: str) -> bool:
            return False

        def append_draft(self, **_kwargs: Any) -> None:
            return None

    backend = DraftBackend(
        [
            {
                "mail_message_id": "1",
                "provider_message_id": "<bad@x>",
                "draft_body": "a",
            },
            {
                "mail_message_id": "2",
                "provider_message_id": "<ok@x>",
                "draft_body": "b",
            },
        ]
    )

    assert worker.write_approved_drafts(backend, Reader) == 1
    assert backend.reports == [("1", False), ("2", True)]


def test_an_existing_draft_is_not_written_twice(worker: ModuleType) -> None:
    original = _message(worker, "<ok@x>")
    appended: list[Any] = []

    class Reader:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def find_by_message_id(self, _message_id: str) -> Any:
            return original

        def draft_exists(self, _in_reply_to: str) -> bool:
            return True

        def append_draft(self, **kwargs: Any) -> None:
            appended.append(kwargs)

    backend = DraftBackend(
        [{"mail_message_id": "1", "provider_message_id": "<ok@x>", "draft_body": "a"}]
    )

    worker.write_approved_drafts(backend, Reader)

    assert appended == [] and backend.reports == [("1", True)]


def test_backoff_doubles_up_to_the_poll_interval(worker: ModuleType) -> None:
    assert worker.backoff_seconds(1) == 15
    assert worker.backoff_seconds(2) == 30
    assert worker.backoff_seconds(3) == 60
    assert worker.backoff_seconds(10) == worker.BACKOFF_MAX_SECONDS
    assert worker.BACKOFF_MAX_SECONDS == worker.POLL_MINUTES * 60


def test_ask_local_model_sends_keep_alive(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}

    def _post(_url: str, json: dict[str, Any], **_kwargs: Any) -> Any:
        captured.update(json)

        class _Response:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict[str, str]:
                return {"response": "{}"}

        return _Response()

    monkeypatch.setattr(httpx, "post", _post)

    worker.ask_local_model("prompt")

    assert captured["keep_alive"] == worker.OLLAMA_KEEP_ALIVE


def test_warm_up_ollama_never_raises_when_ollama_is_unreachable(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _always_fails(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", _always_fails)

    worker.warm_up_ollama()  # must not raise


def test_loop_mode_backs_off_on_a_cycle_failure_instead_of_crashing(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEXO_BACKEND_URL", "http://backend.invalid")
    monkeypatch.setenv("AGENT_WORKER_TOKEN", "token")
    monkeypatch.setenv("GMAIL_IMAP_USER", "user@example.org")
    monkeypatch.setenv("GMAIL_IMAP_APP_PASSWORD", "secret")
    monkeypatch.setattr(worker, "warm_up_ollama", lambda: None)
    sleeps: list[float] = []
    monkeypatch.setattr(worker.time, "sleep", sleeps.append)

    class _StopLooping(Exception):
        pass

    attempts = {"n": 0}

    def _run_cycle(*_args: Any) -> dict[str, int]:
        attempts["n"] += 1
        if attempts["n"] <= 2:
            raise httpx.ConnectError("refused")
        raise _StopLooping

    monkeypatch.setattr(worker, "run_cycle", _run_cycle)

    with pytest.raises(_StopLooping):
        worker.main(["--loop"])

    assert sleeps == [worker.backoff_seconds(1), worker.backoff_seconds(2)]


def test_one_shot_mode_still_exits_on_a_cycle_failure(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unlike `--loop`, a scheduled one-shot run (cron/launchd) should
    fail fast and visibly rather than retry inside a single invocation —
    the next scheduled run is the retry."""
    monkeypatch.setenv("NEXO_BACKEND_URL", "http://backend.invalid")
    monkeypatch.setenv("AGENT_WORKER_TOKEN", "token")
    monkeypatch.setenv("GMAIL_IMAP_USER", "user@example.org")
    monkeypatch.setenv("GMAIL_IMAP_APP_PASSWORD", "secret")
    monkeypatch.setattr(worker, "warm_up_ollama", lambda: None)

    def _always_fails(*_args: Any) -> dict[str, int]:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(worker, "run_cycle", _always_fails)

    with pytest.raises(SystemExit) as exited:
        worker.main([])

    assert exited.value.code == 1
