"""Pat (Communication): reads mail, classifies, summarises, extracts.

See docs/agents/pat.md. Two ways a run gets mail (ADR 0015):

- `PAT_MAIL_SOURCE=mock` (default): the scheduled/manual run reads the
  synthetic `MockMailProvider` and runs the deterministic pipeline here.
- A run started by the local worker (`trigger="worker"`, through
  `POST /agents/pat/mail/ingest`): the batch was already analysed on the
  owner's machine; this run only validates and stores it.

Either way, storing goes through the rules engine (dry-run simulates it),
and every run ends by enforcing the retention window.
"""

from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, time

from sqlmodel import Session, select

from app.agents.core.messaging import publish_message
from app.agents.core.registry import AgentRunResult, register_agent
from app.agents.core.rules import APPROVAL_LEVEL, propose_action
from app.agents.core.runner import StepLogger, run_agent
from app.agents.models import Agent, AgentRun, MailMessage
from app.agents.pat.drafts import DRAFT_REPLY, expire_stale_approved_drafts
from app.agents.pat.provider import MailProvider, MockMailProvider
from app.agents.pat.store import (
    ProcessedMail,
    important_senders_for,
    new_messages,
    process_raw_message,
    purge_old_mail,
    retention_days_for,
    store_messages,
)
from app.core.config import settings
from app.models import get_datetime_utc

# See docs/agents/pat.md "Actions and autonomy". No send action exists at
# all — not even a denied one.
FETCH_NEW_MAIL = "fetch_new_mail"
STORE_MAIL = "store_mail"

WORKER_TRIGGER = "worker"
# Must match app.agents.florentino.agent.JOB_MAIL_EVENT (kept apart so Pat
# doesn't import Florentino).
JOB_MAIL_EVENT = "job_mail"

# The batch a worker-triggered run stores. A context variable rather than
# a handler argument: the runner's handler signature is the same for every
# agent, and this keeps the batch scoped to the one request that set it.
_ingest_batch: ContextVar[list[ProcessedMail] | None] = ContextVar(
    "pat_ingest_batch", default=None
)


def mail_provider() -> MailProvider:
    # The only provider the backend ever runs: real mail is read on the
    # owner's machine, never here.
    return MockMailProvider()


@contextmanager
def _batch(messages: list[ProcessedMail]) -> Iterator[None]:
    token = _ingest_batch.set(messages)
    try:
        yield
    finally:
        _ingest_batch.reset(token)


def run_pat_with_batch(
    session: Session, agent: Agent, messages: list[ProcessedMail]
) -> AgentRun:
    """Starts a Pat run that stores a batch the local worker analysed."""
    with _batch(messages):
        return run_agent(session, agent, trigger=WORKER_TRIGGER)


def _collect(
    step_logger: StepLogger, agent: Agent, run: AgentRun, now: datetime
) -> list[ProcessedMail] | None:
    """Returns the analysed messages for this run, or None when there is
    nothing to fetch here (worker mode, scheduled run)."""
    session = step_logger.session
    batch = _ingest_batch.get()

    with step_logger.step("Fetch new mail") as step:
        if run.trigger == WORKER_TRIGGER:
            if batch is None:
                raise RuntimeError("worker-triggered Pat run without a batch")
            propose_action(
                session,
                agent,
                run,
                FETCH_NEW_MAIL,
                f"Receive {len(batch)} message(s) analysed by the local worker",
            )
            step.detail = f"{len(batch)} message(s) from the local worker"
            return batch

        if settings.PAT_MAIL_SOURCE == "worker":
            step.detail = "Mail arrives from the local worker; nothing to fetch here"
            return None

        provider = mail_provider()
        gate = propose_action(
            session,
            agent,
            run,
            FETCH_NEW_MAIL,
            "Read today's messages from the mock mailbox",
        )
        since = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
        raw = gate.execute(lambda: provider.fetch_new_messages(since))
        if raw is None:  # level 0 always executes; here for the type checker
            raise RuntimeError("fetch_new_mail was not executed (unexpected)")
        senders = important_senders_for(agent)
        processed = [
            process_raw_message(m, important_senders=senders, llm_status="skipped")
            for m in raw
        ]
        step.detail = f"{len(processed)} message(s) from the mock mailbox"
        return processed


def propose_draft(
    session: Session, agent: Agent, run: AgentRun, row: MailMessage, text: str
) -> None:
    """Level 3: the rules engine opens an approval; nothing is written to
    Gmail until the owner approves it. The summary names the recipient
    and category only — never the draft text, which reaches notifications."""
    if agent.autonomy.get(DRAFT_REPLY) != APPROVAL_LEVEL:
        # Drafts only ever go through an approval: at any other level the
        # text would be stored in a proposed action with nothing to wipe
        # it (ADR 0015), so no draft is proposed at all.
        return
    gate = propose_action(
        session,
        agent,
        run,
        DRAFT_REPLY,
        f"Draft a reply to {row.sender} ({row.category})",
        payload={"mail_message_id": str(row.id), "draft_body": text},
    )
    approval = gate.proposed_action.approval
    if approval is None:  # unreachable at level 3; never keep the text
        gate.proposed_action.payload = None
        session.add(gate.proposed_action)
        session.commit()
        return
    row.draft_status = "pending"
    row.draft_approval_id = approval.id
    session.add(row)
    session.commit()


def _hand_over_job_mail(session: Session, agent: Agent, rows: list[MailMessage]) -> int:
    """Job mail goes to Florentino over agent messaging (ADR 0009) — only
    what Pat already stores: sender and the cleaned summary, never a body.
    Without a Florentino agent nothing is published."""
    jobs = [row for row in rows if row.routed_to == "florentino"]
    if not jobs:
        return 0
    florentino = session.exec(select(Agent).where(Agent.slug == "florentino")).first()
    if florentino is None:
        return 0
    for row in jobs:
        publish_message(
            session,
            agent,
            florentino,
            JOB_MAIL_EVENT,
            {
                "mail_message_id": str(row.id),
                "sender": row.sender,
                "summary": row.summary,
                "received_at": row.received_at.isoformat(),
            },
        )
    return len(jobs)


@register_agent("pat", data_sensitivity="private")
def run_pat(step_logger: StepLogger, agent: Agent, run: AgentRun) -> AgentRunResult:
    session = step_logger.session
    now = get_datetime_utc()

    collected = _collect(step_logger, agent, run, now)
    stored = 0
    rows: list[tuple[MailMessage, str | None]] = []
    fresh: list[ProcessedMail] = []

    if collected is not None:
        with step_logger.step("Classify and store") as step:
            fresh = new_messages(session, collected)
            counts = Counter(m.category for m in fresh)
            breakdown = ", ".join(f"{n} {c}" for c, n in sorted(counts.items()))
            gate = propose_action(
                session,
                agent,
                run,
                STORE_MAIL,
                f"Store {len(fresh)} new message(s)"
                + (f": {breakdown}" if breakdown else ""),
            )
            rows = gate.execute(lambda: store_messages(session, fresh)) or []
            stored = len(rows)
            skipped = len(collected) - len(fresh)
            step.detail = f"Stored {stored} of {len(fresh)} new" + (
                f" ({skipped} already known)" if skipped else ""
            )

    handed_over = _hand_over_job_mail(session, agent, [row for row, _ in rows])

    drafts_proposed = 0
    if rows_with_drafts := [(row, text) for row, text in rows if text]:
        with step_logger.step("Propose draft replies") as step:
            for row, text in rows_with_drafts:
                propose_draft(session, agent, run, row, text)
                drafts_proposed += 1
            step.detail = f"{drafts_proposed} draft(s) waiting for approval"

    with step_logger.step("Purge old mail") as step:
        # Not gated by the rules engine on purpose: deleting private data
        # past its retention window is a guarantee of the platform, not a
        # decision for the agent (or its dry-run mode) to make. See
        # docs/agents/pat.md "Data and retention".
        purged = purge_old_mail(session, agent, now)
        given_up = expire_stale_approved_drafts(session, now)
        step.detail = (
            f"Deleted {purged} message(s) older than {retention_days_for(agent)} days"
        ) + (f"; gave up on {given_up} unsaved draft(s)" if given_up else "")

    categories = Counter(m.category for m in fresh)
    needs_review = sum(1 for m in fresh if m.confidence < 0.8)
    output = {
        "source": "worker"
        if run.trigger == WORKER_TRIGGER
        else settings.PAT_MAIL_SOURCE,
        "received": len(collected or []),
        "new": len(fresh),
        "stored": stored,
        "purged": purged,
        "categories": dict(categories),
        "low_confidence": needs_review,
        "drafts_proposed": drafts_proposed,
        "job_mail_handed_over": handed_over,
    }
    if collected is None:
        summary = f"Maintenance only: purged {purged}"
    else:
        summary = f"{len(fresh)} new message(s), {stored} stored"
    return AgentRunResult(summary=summary, output=output)
