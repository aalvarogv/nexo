"""Gmail over IMAP, for the local mail worker only (ADR 0015).

Standard library only and no import from `app`, like `classify.py`: the
worker loads this file by path on the owner's machine. The backend never
runs it — it has no IMAP credential and never will.

Only four IMAP commands are ever issued: `EXAMINE` (a read-only select,
so reading can't change flags), `SEARCH`, `FETCH BODY.PEEK[]` (doesn't
mark messages as seen) and, for drafts, `LIST` + `APPEND`. There is no
code path that sends mail, deletes, moves or flags a message.
"""

import email
import email.policy
import hashlib
import imaplib
import re
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.message import EmailMessage, Message
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

DEFAULT_HOST = "imap.gmail.com"
DEFAULT_TIMEOUT_SECONDS = 30
# Long bodies add nothing to a classification and only cost memory.
BODY_MAX_CHARS = 20_000

_TAG = re.compile(r"<[^>]+>")
_LIST_LINE = re.compile(rb'^\((?P<flags>[^)]*)\) (?P<sep>"[^"]*"|NIL) (?P<name>.+)$')


_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def _searchable(value: str) -> bool:
    """Only printable ASCII without quotes or backslashes goes into a
    quoted IMAP search string (Message-IDs are sender-controlled)."""
    return (
        bool(value)
        and len(value) <= 255
        and all(32 <= ord(c) < 127 and c not in '"\\' for c in value)
    )


class ImapError(Exception):
    """Any IMAP failure, with the server's text but never the credential."""


@dataclass
class ImapMessage:
    message_id: str
    sender: str
    subject: str
    # In memory only, for the duration of one analysis. Never written to
    # disk, logged or sent anywhere.
    body: str
    received_at: datetime
    # Kept only to address a draft reply, never sent to the backend.
    reply_to: str


def _text_body(message: Message) -> str:
    if message.is_multipart():
        plain = html = None
        for part in message.walk():
            if part.get_content_disposition() == "attachment":
                continue
            if part.get_content_type() == "text/plain" and plain is None:
                plain = part
            elif part.get_content_type() == "text/html" and html is None:
                html = part
        chosen = plain or html
        if chosen is None:
            return ""
        text = _decode(chosen)
        return _TAG.sub(" ", text) if chosen is html else text
    text = _decode(message)
    return _TAG.sub(" ", text) if message.get_content_type() == "text/html" else text


def _decode(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def parse_message(raw: bytes) -> ImapMessage:
    message = email.message_from_bytes(raw, policy=email.policy.default)
    sender = str(message.get("From", ""))
    subject = str(message.get("Subject", ""))
    try:
        received_at = parsedate_to_datetime(str(message.get("Date", "")))
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
    except TypeError, ValueError:
        received_at = datetime.now(UTC)
    message_id = str(message.get("Message-ID", "")).strip()
    if not message_id:
        # Stable fallback so deduplication still works without the header.
        digest = hashlib.sha256(
            f"{sender}|{subject}|{received_at}".encode()
        ).hexdigest()
        message_id = f"<{digest[:32]}@no-message-id>"
    reply_to = parseaddr(str(message.get("Reply-To") or sender))[1]
    return ImapMessage(
        message_id=message_id[:255],
        sender=sender,
        subject=subject,
        body=_text_body(message)[:BODY_MAX_CHARS],
        received_at=received_at,
        reply_to=reply_to,
    )


def _imap_date(day: date) -> str:
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{day.day:02d}-{months[day.month - 1]}-{day.year}"


def _check(status: str, what: str) -> None:
    if status != "OK":
        raise ImapError(f"{what} failed: {status}")


class GmailImapReader:
    """One short-lived connection per worker cycle."""

    def __init__(
        self,
        user: str,
        app_password: str,
        host: str = DEFAULT_HOST,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        connection_factory: type[imaplib.IMAP4] | None = None,
    ) -> None:
        self._user = user
        self._password = app_password
        self._host = host
        self._timeout = timeout
        self._factory = connection_factory
        self._conn: imaplib.IMAP4 | None = None

    def __enter__(self) -> GmailImapReader:
        try:
            if self._factory is not None:
                conn = self._factory(self._host)
            else:
                conn = imaplib.IMAP4_SSL(
                    self._host,
                    ssl_context=ssl.create_default_context(),
                    timeout=self._timeout,
                )
            conn.login(self._user, self._password)
        except (imaplib.IMAP4.error, OSError) as exc:
            # The exception text from a failed LOGIN never contains the
            # password, but say only what's needed anyway.
            raise ImapError(
                f"could not log in to {self._host}: {type(exc).__name__}"
            ) from None
        self._conn = conn
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._conn is not None:
            try:
                self._conn.logout()
            except imaplib.IMAP4.error, OSError:
                pass
            self._conn = None

    @property
    def conn(self) -> imaplib.IMAP4:
        if self._conn is None:
            raise ImapError("not connected")
        return self._conn

    def fetch_since(self, since: date, limit: int) -> list[ImapMessage]:
        """The newest `limit` messages in INBOX received on or after
        `since`, read without marking anything as seen."""
        status, data = self.conn.select("INBOX", readonly=True)
        _check(status, "EXAMINE INBOX")
        status, data = self.conn.search(None, "SINCE", _imap_date(since))
        _check(status, "SEARCH")
        ids = (data[0] or b"").split() if data else []
        messages: list[ImapMessage] = []
        for message_id in ids[-limit:]:
            status, fetched = self.conn.fetch(message_id.decode(), "(BODY.PEEK[])")
            _check(status, "FETCH")
            for item in fetched:
                if isinstance(item, tuple) and len(item) == 2:
                    messages.append(parse_message(item[1]))
        return messages

    def find_by_message_id(self, message_id: str) -> ImapMessage | None:
        """The original of a draft reply, looked up again so its subject
        and reply-to address never had to leave this machine."""
        status, data = self.conn.select("INBOX", readonly=True)
        _check(status, "EXAMINE INBOX")
        if not _searchable(message_id):
            return None
        status, data = self.conn.search(None, "HEADER", "Message-ID", f'"{message_id}"')
        _check(status, "SEARCH")
        ids = (data[0] or b"").split() if data else []
        if not ids:
            return None
        # HEADER search is a substring match: only an exact Message-ID counts,
        # or a sender could steer the reply onto a different mail.
        for found_id in reversed(ids):
            status, fetched = self.conn.fetch(found_id.decode(), "(BODY.PEEK[])")
            _check(status, "FETCH")
            for item in fetched:
                if isinstance(item, tuple) and len(item) == 2:
                    parsed = parse_message(item[1])
                    if parsed.message_id == message_id:
                        return parsed
        return None

    def draft_exists(self, in_reply_to: str) -> bool:
        """Whether a draft replying to this message is already in Drafts, so
        a retried cycle never writes the same draft twice."""
        if not _searchable(in_reply_to):
            return False
        status, data = self.conn.select(self.drafts_folder(), readonly=True)
        _check(status, "EXAMINE Drafts")
        status, data = self.conn.search(
            None, "HEADER", "In-Reply-To", f'"{in_reply_to}"'
        )
        _check(status, "SEARCH")
        for found_id in (data[0] or b"").split() if data else []:
            status, fetched = self.conn.fetch(
                found_id.decode(), "(BODY.PEEK[HEADER.FIELDS (IN-REPLY-TO)])"
            )
            _check(status, "FETCH")
            for item in fetched:
                if isinstance(item, tuple) and len(item) == 2:
                    header = email.message_from_bytes(
                        item[1], policy=email.policy.default
                    )
                    if str(header.get("In-Reply-To", "")).strip() == in_reply_to:
                        return True
        return False

    def drafts_folder(self) -> str:
        """The folder flagged `\\Drafts` (RFC 6154 SPECIAL-USE), whatever
        its localised name is. Never guessed from the name."""
        status, data = self.conn.list()
        _check(status, "LIST")
        for line in data or []:
            if not isinstance(line, bytes):
                continue
            match = _LIST_LINE.match(line)
            if match and b"\\drafts" in match["flags"].lower().split():
                return match["name"].decode()
        raise ImapError("no folder with the \\Drafts attribute")

    def append_draft(
        self, *, to: str, subject: str, body: str, in_reply_to: str | None
    ) -> None:
        """Writes a draft into the Drafts folder. It is never sent: IMAP
        has no send command, and the message only gets the `\\Draft` flag."""
        draft = EmailMessage()
        draft["From"] = self._user
        draft["To"] = ", ".join(a for _, a in getaddresses([to]) if a)
        # Sender-controlled header text: no control characters or folds.
        subject = _CONTROL.sub(" ", subject).strip()[:250]
        draft["Subject"] = (
            subject if subject.lower().startswith("re:") else f"Re: {subject}"
        )
        if in_reply_to:
            draft["In-Reply-To"] = in_reply_to
            draft["References"] = in_reply_to
        draft.set_content(body)
        status, data = self.conn.append(
            self.drafts_folder(),
            "(\\Draft)",
            imaplib.Time2Internaldate(time.time()),
            draft.as_bytes(),
        )
        _check(status, "APPEND")
