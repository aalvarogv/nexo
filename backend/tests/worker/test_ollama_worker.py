"""The local worker lives outside the backend package (it runs on the
owner's machine, ADR 0011); loaded here by path so its startup check is
tested with the rest of the suite."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.core.llm import LLM_JOB_LEASE_MINUTES
from app.core.config import settings

WORKER_PATH = Path(__file__).resolve().parents[3] / "worker" / "ollama_worker.py"


@pytest.fixture(scope="module")
def worker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ollama_worker", WORKER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Don't leave a __pycache__ next to the worker script.
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_a_timeout_below_the_lease_is_accepted(worker: ModuleType) -> None:
    worker.check_timeout_fits_lease(120, 600)


@pytest.mark.parametrize("timeout", [600, 900])
def test_a_timeout_at_or_above_the_lease_is_refused(
    worker: ModuleType, timeout: float
) -> None:
    with pytest.raises(worker.TimeoutExceedsLeaseError, match="must be below"):
        worker.check_timeout_fits_lease(timeout, 600)


def test_a_non_positive_timeout_is_refused(worker: ModuleType) -> None:
    with pytest.raises(worker.TimeoutExceedsLeaseError, match="positive"):
        worker.check_timeout_fits_lease(0, 600)


def test_the_default_timeout_fits_the_default_lease(worker: ModuleType) -> None:
    worker.check_timeout_fits_lease(
        worker.OLLAMA_TIMEOUT_SECONDS, LLM_JOB_LEASE_MINUTES * 60
    )


def test_main_exits_before_polling_when_the_timeout_exceeds_the_lease(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEXO_BACKEND_URL", "http://backend.invalid")
    monkeypatch.setenv("AGENT_WORKER_TOKEN", "token")
    monkeypatch.setattr(worker, "OLLAMA_TIMEOUT_SECONDS", 900.0)
    monkeypatch.setattr(worker, "fetch_lease_seconds", lambda *_args: 600)

    def _must_not_poll(*_args: object) -> None:
        raise AssertionError("polled despite an invalid timeout")

    monkeypatch.setattr(worker, "claim_job", _must_not_poll)

    with pytest.raises(SystemExit) as exited:
        worker.main()
    assert exited.value.code == 1


def test_the_settings_endpoint_reports_the_lease(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AGENT_WORKER_TOKEN", "the-real-token")

    response = client.get(
        f"{settings.API_V1_STR}/agents/llm-jobs/settings",
        headers={"X-Worker-Token": "the-real-token"},
    )

    assert response.status_code == 200
    assert response.json() == {"lease_seconds": LLM_JOB_LEASE_MINUTES * 60}


def test_the_settings_endpoint_requires_the_worker_token(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/agents/llm-jobs/settings")
    assert response.status_code == 403


def test_backoff_doubles_up_to_the_cap(worker: ModuleType) -> None:
    assert worker.backoff_seconds(1) == 5
    assert worker.backoff_seconds(2) == 10
    assert worker.backoff_seconds(3) == 20
    assert worker.backoff_seconds(10) == worker.BACKOFF_MAX_SECONDS


def test_fetch_lease_seconds_retries_past_a_connection_error(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(worker.time, "sleep", sleeps.append)
    attempts = {"n": 0}

    def _get(*_args: Any, **_kwargs: Any) -> Any:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise httpx.ConnectError("refused")

        class _Response:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict[str, int]:
                return {"lease_seconds": 600}

        return _Response()

    monkeypatch.setattr(httpx, "get", _get)

    assert worker.fetch_lease_seconds("http://backend.invalid", {}) == 600
    assert attempts["n"] == 3
    assert sleeps == [worker.backoff_seconds(1), worker.backoff_seconds(2)]


def test_fetch_lease_seconds_gives_up_after_too_many_failures(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker.time, "sleep", lambda *_a: None)

    def _always_fails(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", _always_fails)

    with pytest.raises(httpx.ConnectError):
        worker.fetch_lease_seconds("http://backend.invalid", {})


def test_run_on_ollama_sends_keep_alive(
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

    worker.run_on_ollama("prompt", {})

    assert captured["keep_alive"] == worker.OLLAMA_KEEP_ALIVE


def test_warm_up_ollama_never_raises_when_ollama_is_unreachable(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _always_fails(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", _always_fails)

    worker.warm_up_ollama()  # must not raise


def test_main_backs_off_on_a_claim_failure_instead_of_crashing(
    worker: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEXO_BACKEND_URL", "http://backend.invalid")
    monkeypatch.setenv("AGENT_WORKER_TOKEN", "token")
    monkeypatch.setattr(worker, "fetch_lease_seconds", lambda *_a: 600)
    monkeypatch.setattr(worker, "warm_up_ollama", lambda: None)
    sleeps: list[float] = []
    monkeypatch.setattr(worker.time, "sleep", sleeps.append)

    class _StopPolling(Exception):
        pass

    attempts = {"n": 0}

    def _claim_job(*_args: Any) -> dict[str, Any] | None:
        attempts["n"] += 1
        if attempts["n"] <= 2:
            raise httpx.ConnectError("refused")
        raise _StopPolling

    monkeypatch.setattr(worker, "claim_job", _claim_job)

    with pytest.raises(_StopPolling):
        worker.main()

    assert sleeps == [worker.backoff_seconds(1), worker.backoff_seconds(2)]
