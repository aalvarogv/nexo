"""Pat's mail worker lives outside the backend package (ADR 0015); loaded
by path. No real IMAP, Ollama or backend: everything is faked."""

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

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
    assert set(item) == {
        "provider_message_id",
        "sender",
        "received_at",
        "category",
        "confidence",
        "summary",
        "dates",
        "tasks",
        "llm_status",
    }
    assert "SECRET-BODY-MARKER" not in item["summary"]
    assert item["sender"] == "lucia@example.org"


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

    analysis, status = worker.analyse_message(
        "x@example.org",
        "Hi",
        "Any news? Meet on 2027-01-20.",
        datetime(2027, 1, 8, tzinfo=UTC),
        frozenset(),
    )

    assert status == "done"
    assert analysis.category == "important"
    assert analysis.dates == ["2027-01-20"]  # the model's invented date is dropped


def test_an_off_contract_model_answer_keeps_the_deterministic_result(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        worker, "ask_local_model", lambda *_a, **_k: ({"category": "urgent"}, None)
    )

    analysis, status = worker.analyse_message(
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

    _, status = worker.analyse_message(
        "Shop <newsletter@shop-example.com>",
        "Weekend sale: 50% descuento",
        "Unsubscribe here.",
        datetime(2027, 1, 8, tzinfo=UTC),
        frozenset(),
    )

    assert status == "not_needed"
