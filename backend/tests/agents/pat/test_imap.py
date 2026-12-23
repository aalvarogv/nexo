"""GmailImapReader against a fake IMAP connection — never a real server."""

import email
import email.policy
from datetime import UTC, date, datetime
from email.message import EmailMessage
from typing import Any

import pytest

from app.agents.pat import imap


def _raw(
    *,
    subject: str = "Hello",
    body: str = "Plain body",
    message_id: str | None = "<m1@example.com>",
    html: str | None = None,
) -> bytes:
    message = EmailMessage()
    message["From"] = "Ana Pérez <ana@example.org>"
    message["To"] = "owner@example.com"
    message["Subject"] = subject
    message["Date"] = "Fri, 08 Jan 2027 09:30:00 +0100"
    if message_id:
        message["Message-ID"] = message_id
    message.set_content(body)
    if html:
        message.add_alternative(html, subtype="html")
    message.add_attachment(
        b"secret", maintype="application", subtype="pdf", filename="a.pdf"
    )
    return message.as_bytes()


class FakeImap:
    instances: list[FakeImap] = []

    def __init__(self, host: str) -> None:
        self.host = host
        self.calls: list[tuple[Any, ...]] = []
        self.mailbox = [_raw(), _raw(subject="Second", message_id="<m2@example.com>")]
        self.folders = [
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Borradores ES"',
            b'(\\HasNoChildren \\Sent) "/" "[Gmail]/Enviados"',
        ]
        self.appended: list[tuple[str, str, bytes]] = []
        FakeImap.instances.append(self)

    def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
        self.calls.append(("login", user))
        if password != "app-password":
            raise imap.imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b"ok"]

    def select(self, mailbox: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        self.calls.append(("select", mailbox, readonly))
        return "OK", [str(len(self.mailbox)).encode()]

    def search(self, charset: Any, *criteria: str) -> tuple[str, list[bytes]]:
        self.calls.append(("search", *criteria))
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.mailbox)))]

    def fetch(self, ids: str, parts: str) -> tuple[str, list[Any]]:
        self.calls.append(("fetch", ids, parts))
        return "OK", [(b"1 (BODY[] {n})", self.mailbox[int(ids) - 1]), b")"]

    def list(self) -> tuple[str, list[bytes]]:
        self.calls.append(("list",))
        return "OK", self.folders

    def append(
        self, folder: str, flags: str, when: str, message: bytes
    ) -> tuple[str, list[bytes]]:
        self.calls.append(("append", folder, flags))
        self.appended.append((folder, flags, message))
        return "OK", [b"APPEND completed"]

    def logout(self) -> tuple[str, list[bytes]]:
        self.calls.append(("logout",))
        return "BYE", [b""]


def _reader(password: str = "app-password") -> imap.GmailImapReader:
    return imap.GmailImapReader(
        "owner@example.com", password, connection_factory=FakeImap
    )  # type: ignore[arg-type]


def test_reads_inbox_read_only_without_marking_mail_as_seen() -> None:
    with _reader() as reader:
        messages = reader.fetch_since(date(2027, 1, 7), limit=10)
        fake = reader.conn

    assert [m.message_id for m in messages] == ["<m1@example.com>", "<m2@example.com>"]
    calls = fake.calls  # type: ignore[attr-defined]
    assert ("select", "INBOX", True) in calls
    assert ("search", "SINCE", "07-Jan-2027") in calls
    assert all(c[2] == "(BODY.PEEK[])" for c in calls if c[0] == "fetch")
    assert {c[0] for c in calls} <= {"login", "select", "search", "fetch", "logout"}


def test_fetch_keeps_only_the_newest_messages_up_to_the_limit() -> None:
    with _reader() as reader:
        messages = reader.fetch_since(date(2027, 1, 7), limit=1)

    assert [m.message_id for m in messages] == ["<m2@example.com>"]


def test_a_failed_login_never_echoes_the_password() -> None:
    with pytest.raises(imap.ImapError) as caught:
        with _reader(password="wrong-secret-value"):
            pass

    assert "wrong-secret-value" not in str(caught.value)


def test_parse_prefers_plain_text_and_ignores_attachments() -> None:
    parsed = imap.parse_message(_raw(body="Plain wins", html="<p>HTML loses</p>"))

    assert parsed.body.strip() == "Plain wins"
    assert parsed.sender == "Ana Pérez <ana@example.org>"
    assert parsed.received_at == datetime(2027, 1, 8, 8, 30, tzinfo=UTC)
    assert parsed.reply_to == "ana@example.org"


def test_parse_falls_back_to_stripped_html() -> None:
    message = EmailMessage()
    message["From"] = "x@example.com"
    message["Subject"] = "Only HTML"
    message.set_content("<p>Hello <b>there</b></p>", subtype="html")

    parsed = imap.parse_message(message.as_bytes())

    assert "<" not in parsed.body and "Hello" in parsed.body


def test_parse_builds_a_stable_id_when_message_id_is_missing() -> None:
    first = imap.parse_message(_raw(message_id=None))
    second = imap.parse_message(_raw(message_id=None))

    assert first.message_id == second.message_id
    assert first.message_id.endswith("@no-message-id>")


def test_drafts_folder_is_found_by_its_special_use_flag_not_its_name() -> None:
    with _reader() as reader:
        assert reader.drafts_folder() == '"[Gmail]/Borradores ES"'


def test_no_drafts_flag_is_an_error_not_a_guess() -> None:
    with _reader() as reader:
        reader.conn.folders = [b'(\\HasNoChildren) "/" "Drafts"']  # type: ignore[attr-defined]
        with pytest.raises(imap.ImapError):
            reader.drafts_folder()


def test_append_draft_writes_a_flagged_draft_reply() -> None:
    with _reader() as reader:
        reader.append_draft(
            to="Ana <ana@example.org>",
            subject="Chapter 2",
            body="Sure, I'll send them tomorrow.",
            in_reply_to="<m1@example.com>",
        )
        folder, flags, raw = reader.conn.appended[0]  # type: ignore[attr-defined]

    draft = email.message_from_bytes(raw, policy=email.policy.default)
    assert folder == '"[Gmail]/Borradores ES"'
    assert flags == "(\\Draft)"
    assert draft["Subject"] == "Re: Chapter 2"
    assert draft["To"] == "ana@example.org"
    assert draft["In-Reply-To"] == "<m1@example.com>"


def test_find_by_message_id_searches_the_header_read_only() -> None:
    with _reader() as reader:
        found = reader.find_by_message_id("<m2@example.com>")
        calls = reader.conn.calls  # type: ignore[attr-defined]

    assert found is not None and found.subject == "Second"
    assert ("search", "HEADER", "Message-ID", '"<m2@example.com>"') in calls
    assert ("select", "INBOX", True) in calls


def test_a_message_id_with_quotes_is_never_searched() -> None:
    with _reader() as reader:
        assert reader.find_by_message_id('<a" OR ALL "@x>') is None


def test_find_by_message_id_requires_an_exact_match() -> None:
    # The fake's SEARCH returns every message; only the exact id may win,
    # not the newest substring match.
    with _reader() as reader:
        found = reader.find_by_message_id("<m1@example.com>")
        partial = reader.find_by_message_id("@example.com")

    assert found is not None and found.message_id == "<m1@example.com>"
    assert partial is None


@pytest.mark.parametrize("bad_id", ["<é@x>", "<a\r\nX@x>", "", "<a\\b@x>"])
def test_unsafe_message_ids_are_never_searched(bad_id: str) -> None:
    with _reader() as reader:
        assert reader.find_by_message_id(bad_id) is None
        assert reader.draft_exists(bad_id) is False


def test_draft_subject_loses_control_characters() -> None:
    with _reader() as reader:
        reader.append_draft(
            to="ana@example.org",
            subject="Hi\r\nBcc: x@evil.example",
            body="b",
            in_reply_to=None,
        )
        raw = reader.conn.appended[0][2]  # type: ignore[attr-defined]

    draft = email.message_from_bytes(raw, policy=email.policy.default)
    assert draft["Bcc"] is None
    assert draft["Subject"] == "Re: Hi Bcc: x@evil.example"
