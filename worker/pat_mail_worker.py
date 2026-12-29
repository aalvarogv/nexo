# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx"]
# ///
"""Pat's local mail worker: reads Gmail over IMAP on the owner's machine,
analyses each message locally (deterministic rules, then Ollama for the
low-confidence ones) and sends Nexo only the reduced result. See
docs/decisions/0015-pat-gmail-imap-local-worker.md and docs/agents/pat.md
("Running the mail worker").

Full bodies never leave this process: they are not written to disk, not
logged, and not sent to the backend. This script prints counts only.

    NEXO_BACKEND_URL=... AGENT_WORKER_TOKEN=... \\
    GMAIL_IMAP_USER=... GMAIL_IMAP_APP_PASSWORD=... \\
    uv run worker/pat_mail_worker.py            # one cycle, then exit
    uv run worker/pat_mail_worker.py --loop     # every PAT_POLL_MINUTES
    uv run worker/pat_mail_worker.py --eval [model]   # compare local models

Optional: GMAIL_IMAP_HOST (imap.gmail.com), PAT_LOOKBACK_DAYS (2),
PAT_FETCH_LIMIT (50), PAT_POLL_MINUTES (30), OLLAMA_MODEL (gemma3:4b),
OLLAMA_TIMEOUT_SECONDS (120 — on a CPU-only machine, where a single
inference can take minutes, set this to 300 or higher), OLLAMA_KEEP_ALIVE
(30m, so the model stays loaded between cycles instead of reloading from
disk each time).

In `--loop` mode, a cycle that fails on a network error (IMAP or the
backend — e.g. Render's free tier waking from its own cold start) never
crashes the worker: it backs off before the next cycle instead of
waiting the full `PAT_POLL_MINUTES`, doubling from 15s up to that normal
interval, and resets once a cycle succeeds. The model is also warmed up
once at startup (an empty-prompt request, Ollama's own idiom) so the
first real message doesn't pay its load time against its own timeout.

`classify.py`, `imap.py` and `eval_cases.py` are loaded by path from the
backend's source tree: they are standard-library-only on purpose, so this
script still doesn't import the backend package (ADR 0011).
"""

import importlib.util
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx

PAT_SOURCE = Path(__file__).resolve().parents[1] / "backend" / "app" / "agents" / "pat"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "gemma3:4b")
OLLAMA_KEEP_ALIVE = os.environ.get("OLLAMA_KEEP_ALIVE", "30m")
OLLAMA_TIMEOUT_SECONDS = float(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120"))
LOOKBACK_DAYS = int(os.environ.get("PAT_LOOKBACK_DAYS", "2"))
FETCH_LIMIT = int(os.environ.get("PAT_FETCH_LIMIT", "50"))
POLL_MINUTES = int(os.environ.get("PAT_POLL_MINUTES", "30"))
INGEST_BATCH = 50
BACKOFF_BASE_SECONDS = 15
BACKOFF_MAX_SECONDS = POLL_MINUTES * 60


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"pat_{name}", PAT_SOURCE / f"{name}.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name}.py from {PAT_SOURCE}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses need the module registered
    spec.loader.exec_module(module)
    return module


classify = _load("classify")
imap = _load("imap")


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        print(f"missing required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


def ask_local_model(
    prompt: str,
    model: str = OLLAMA_MODEL,
    *,
    schema: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Returns (raw JSON, None) or (None, reason). The reason never
    includes the prompt — it holds the mail body."""
    try:
        response = httpx.post(
            OLLAMA_URL,
            json={
                "model": model,
                "prompt": prompt,
                "format": schema or classify.LLM_RESPONSE_SCHEMA,
                "stream": False,
                "options": {"temperature": 0},
                "keep_alive": OLLAMA_KEEP_ALIVE,
            },
            timeout=OLLAMA_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except httpx.TimeoutException:
        return None, "timeout"
    except httpx.HTTPError as error:
        return None, type(error).__name__
    try:
        return json.loads(response.json().get("response", "")), None
    except ValueError:
        return None, "invalid JSON"


def warm_up_ollama(model: str = OLLAMA_MODEL) -> None:
    """Pre-loads `model` into memory before the first real message is
    analysed, with an empty-prompt request (Ollama's own idiom) and the
    same `keep_alive` every real call uses. On a CPU-only machine the
    model's first load can take long enough to blow a message's own
    timeout otherwise. Best-effort: a failure here never stops the
    worker from starting — the first real call just pays the cold-load
    cost instead."""
    try:
        httpx.post(
            OLLAMA_URL,
            json={"model": model, "prompt": "", "keep_alive": OLLAMA_KEEP_ALIVE},
            timeout=OLLAMA_TIMEOUT_SECONDS,
        )
        print(f"warmed up {model} (keep_alive={OLLAMA_KEEP_ALIVE})")
    except httpx.HTTPError as error:
        print(
            f"could not warm up {model} ({type(error).__name__}); it will "
            "load on first use instead",
            file=sys.stderr,
        )


def backoff_seconds(attempt: int) -> float:
    """15s, 30s, 60s, ... capped at `BACKOFF_MAX_SECONDS` (the normal
    poll interval) — `attempt` is 1-based (the first retry)."""
    return float(min(BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)), BACKOFF_MAX_SECONDS))


def analyse_message(
    sender: str,
    subject: str,
    body: str,
    received_at: datetime,
    important_senders: frozenset[str],
    *,
    model: str | None = OLLAMA_MODEL,
) -> tuple[Any, str, int]:
    """Deterministic first; the local model only below the threshold.
    Returns (MailAnalysis, llm_status, model_latency_ms — 0 when the
    model wasn't called)."""
    analysis = classify.analyse(sender, subject, body, received_at, important_senders)
    if analysis.confidence >= classify.CONFIDENCE_THRESHOLD or model is None:
        return analysis, ("not_needed" if model is not None else "skipped"), 0
    start = time.perf_counter()
    raw, _reason = ask_local_model(
        classify.build_llm_prompt(sender, subject, body, received_at.date()), model
    )
    latency_ms = round((time.perf_counter() - start) * 1000)
    reviewed = classify.parse_llm_result(raw)
    if reviewed is None:
        # Off-contract or failed: keep the deterministic result, flagged.
        return analysis, "failed", latency_ms
    # Dates come from the rules only: they are found verbatim in the text.
    # In the eval run the model added dates that weren't there (e.g. the
    # day the mail arrived), so its dates are not trusted.
    reviewed.dates = analysis.dates
    if not reviewed.tasks:
        reviewed.tasks = analysis.tasks
    return reviewed, "done", latency_ms


def draft_for(
    message: Any, analysis: Any, *, model: str | None = OLLAMA_MODEL
) -> str | None:
    """A draft reply, only for mail a real person sent asking something.
    Written by the local model, or the fixed template if that fails.

    No longer called from `run_cycle` — the redesigned Inbox drafts only
    on request, from the stored summary (`app.agents.pat.drafts.
    request_draft_reply`), since by the time the owner clicks "Draft a
    reply" this script's own `message.body` is long gone (cleared right
    after analysis, below). Kept here, body-grounded and already tested,
    for the higher-quality re-fetch-by-id version tracked in the linked
    GitHub issue."""
    if not classify.wants_reply(
        message.sender, analysis.category, message.body, analysis.tasks
    ):
        return None
    if model is not None:
        raw, _reason = ask_local_model(
            classify.build_draft_prompt(message.sender, message.subject, message.body),
            model,
            schema=classify.DRAFT_RESPONSE_SCHEMA,
        )
        if (reply := classify.parse_draft_result(raw)) is not None:
            return reply
    return classify.template_reply(message.body)


def to_ingest_item(message: Any, analysis: Any, llm_status: str) -> dict[str, Any]:
    """The only shape that ever leaves this machine (ADR 0015)."""
    return {
        "provider_message_id": message.message_id,
        "sender": classify.sender_for_storage(message.sender),
        "subject": classify.clean_text(message.subject)[:255],
        "received_at": message.received_at.isoformat(),
        "category": analysis.category,
        "confidence": round(analysis.confidence, 3),
        "summary": analysis.summary[: classify.SUMMARY_MAX_CHARS],
        "dates": analysis.dates,
        "tasks": analysis.tasks,
        "llm_status": llm_status,
    }


class Backend:
    def __init__(self, url: str, token: str) -> None:
        self._client = httpx.Client(
            base_url=f"{url.rstrip('/')}/api/v1/agents/pat",
            headers={"X-Worker-Token": token},
            timeout=60,
        )

    def important_senders(self) -> frozenset[str]:
        response = self._client.get("/worker-config")
        response.raise_for_status()
        return frozenset(response.json()["important_senders"])

    def known_ids(self, ids: list[str]) -> set[str]:
        response = self._client.post("/mail/known", json={"provider_message_ids": ids})
        response.raise_for_status()
        return set(response.json()["known_ids"])

    def approved_drafts(self) -> list[dict[str, Any]]:
        response = self._client.get("/drafts/approved")
        response.raise_for_status()
        return response.json()

    def report_draft(self, mail_message_id: str, *, saved: bool) -> None:
        response = self._client.post(
            f"/drafts/{mail_message_id}/outcome", json={"saved": saved}
        )
        if response.status_code != 409:  # already finished: nothing to do
            response.raise_for_status()

    def ingest(self, items: list[dict[str, Any]]) -> dict[str, Any] | None:
        """None when Pat is busy or paused (409/423): try next cycle."""
        response = self._client.post("/mail/ingest", json={"messages": items})
        if response.status_code in (409, 423):
            return None
        response.raise_for_status()
        return response.json()


def run_cycle(backend: Backend, reader_factory: Any) -> dict[str, int]:
    since = (datetime.now(UTC) - timedelta(days=LOOKBACK_DAYS)).date()
    with reader_factory() as reader:
        messages = reader.fetch_since(since, FETCH_LIMIT)
    known = backend.known_ids([m.message_id for m in messages]) if messages else set()
    fresh = [m for m in messages if m.message_id not in known]
    senders = backend.important_senders() if fresh else frozenset()

    items, reviewed = [], 0
    for message in fresh:
        analysis, status, _latency_ms = analyse_message(
            message.sender, message.subject, message.body, message.received_at, senders
        )
        reviewed += status == "done"
        # No draft_reply here any more — drafting is on request only now
        # (see draft_for's own docstring above).
        items.append(to_ingest_item(message, analysis, status))
        message.body = ""  # drop the text as soon as it's analysed

    stored = 0
    for start in range(0, len(items), INGEST_BATCH):
        run = backend.ingest(items[start : start + INGEST_BATCH])
        if run is None:
            print("Pat is busy or paused; the rest waits for the next cycle")
            break
        stored += int((run.get("output") or {}).get("stored", 0))
    return {
        "read": len(messages),
        "new": len(fresh),
        "reviewed": reviewed,
        "stored": stored,
    }


def write_approved_drafts(backend: Any, reader_factory: Any) -> int:
    """Writes each approved draft into Gmail's Drafts as a reply to its
    original. Never sends. Returns how many were written."""
    drafts = backend.approved_drafts()
    if not drafts:
        return 0
    written = 0
    with reader_factory() as reader:
        for draft in drafts:
            # One bad draft (a hostile Message-ID, an odd subject) must not
            # stop the others or crash the worker on every cycle.
            try:
                original = reader.find_by_message_id(draft["provider_message_id"])
                if original is None:
                    backend.report_draft(draft["mail_message_id"], saved=False)
                    continue
                if not reader.draft_exists(original.message_id):
                    reader.append_draft(
                        to=original.reply_to,
                        subject=original.subject,
                        body=draft["draft_body"],
                        in_reply_to=original.message_id,
                    )
                backend.report_draft(draft["mail_message_id"], saved=True)
                written += 1
            except (ValueError, UnicodeError, imap.ImapError) as error:
                print(f"draft failed: {type(error).__name__}", file=sys.stderr)
                backend.report_draft(draft["mail_message_id"], saved=False)
    return written


def run_eval(model: str) -> None:
    """The eval set through the full local pipeline, deterministic-only vs
    with `model`. Synthetic cases only; nothing is sent anywhere. Reports
    the model's own latency too, averaged only over the cases that
    actually called it (most are confident enough not to)."""
    cases = _load("eval_cases")
    received = datetime.fromisoformat(cases.RECEIVED_AT)
    totals = {"deterministic": 0, model: 0}
    latencies_ms: list[int] = []
    for case in cases.PAT_EVAL_CASES:
        spec = case["input"]
        senders = frozenset(spec.get("important_senders", []))
        for label, use_model in (("deterministic", None), (model, model)):
            analysis, status, latency_ms = analyse_message(
                spec["sender"],
                spec["subject"],
                spec["body"],
                received,
                senders,
                model=use_model,
            )
            date_values = classify.date_values(analysis.dates)
            ok = {"category": analysis.category, "dates": date_values} == case[
                "expected"
            ]
            totals[label] += ok
            if label == model and status in ("done", "failed"):
                latencies_ms.append(latency_ms)
            if label == model and not ok:
                print(f"  miss: {case['name']} -> {analysis.category} {date_values}")
    n = len(cases.PAT_EVAL_CASES)
    for label, passed in totals.items():
        print(f"{label}: {passed}/{n} ({passed / n:.0%})")
    if latencies_ms:
        avg = round(sum(latencies_ms) / len(latencies_ms))
        print(
            f"{model} latency: avg {avg} ms over {len(latencies_ms)} call(s) "
            f"(min {min(latencies_ms)}, max {max(latencies_ms)})"
        )
    else:
        print(f"{model} latency: not called (every case was confident enough)")


def main(argv: list[str]) -> None:
    if argv[:1] == ["--eval"]:
        run_eval(argv[1] if len(argv) > 1 else OLLAMA_MODEL)
        return

    backend = Backend(_env("NEXO_BACKEND_URL"), _env("AGENT_WORKER_TOKEN"))
    user, password = _env("GMAIL_IMAP_USER"), _env("GMAIL_IMAP_APP_PASSWORD")
    host = os.environ.get("GMAIL_IMAP_HOST", imap.DEFAULT_HOST)

    def reader_factory() -> Any:
        return imap.GmailImapReader(user, password, host=host)

    warm_up_ollama()

    failures = 0
    while True:
        try:
            counts = run_cycle(backend, reader_factory)
            drafts = write_approved_drafts(backend, reader_factory)
            print(
                f"read {counts['read']}, new {counts['new']}, "
                f"model-reviewed {counts['reviewed']}, stored {counts['stored']}, "
                f"drafts written {drafts}"
            )
            failures = 0
        except (imap.ImapError, httpx.HTTPError) as error:
            # Type and short text only: never a body or a credential.
            print(f"cycle failed: {type(error).__name__}: {error}", file=sys.stderr)
            if "--loop" not in argv:
                sys.exit(1)
            failures += 1
            delay = backoff_seconds(failures)
            print(
                f"retrying in {delay:g}s (consecutive failures: {failures})",
                file=sys.stderr,
            )
            time.sleep(delay)
            continue
        if "--loop" not in argv:
            return
        time.sleep(POLL_MINUTES * 60)


if __name__ == "__main__":
    main(sys.argv[1:])
