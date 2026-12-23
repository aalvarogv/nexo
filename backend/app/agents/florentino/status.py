"""Status updates from job mail Pat routed to Florentino (Block 9).

Pat hands over only what it stores — the sender and a short, cleaned
summary (ADR 0015) — so this is deterministic keyword matching on that
summary plus matching the sender's domain against tracked applications.
The result is only ever a level-3 proposal: the owner approves every
status change in the approvals inbox.
"""

import re
from email.utils import parseaddr

# Checked in order: the first that matches wins. A rejection that also
# mentions "interview" ("after your interview, we decided...") is a
# rejection, so rejections come first.
_STATUS_SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "rejected",
        re.compile(
            r"(unfortunately|regret to inform|not (be )?moving forward|other candidates"
            r"|decided not to|lamentablemente|no (vamos a )?seguir adelante|otros candidatos"
            r"|no ha sido seleccionad[oa])",
            re.I,
        ),
    ),
    (
        "offer",
        re.compile(
            r"(pleased to offer|job offer|offer letter|we'd like to offer|we would like to offer"
            r"|oferta de (trabajo|empleo)|nos complace ofrecer)",
            re.I,
        ),
    ),
    (
        "interview",
        re.compile(
            r"(interview|schedule a call|next step|entrevista|siguiente fase|videollamada)",
            re.I,
        ),
    ),
    (
        "applied",
        re.compile(
            r"(received your application|thank you for applying|application (was )?received"
            r"|hemos recibido tu candidatura|gracias por (tu|su) candidatura)",
            re.I,
        ),
    ),
)

# Moving backwards (e.g. an "application received" auto-reply arriving
# after an interview invitation) is never proposed.
_ORDER = {
    "saved": 0,
    "applied": 1,
    "interview": 2,
    "offer": 3,
    "rejected": 3,
    "ghosted": 1,
}
_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")


def infer_status(summary: str) -> str | None:
    for status, pattern in _STATUS_SIGNALS:
        if pattern.search(summary):
            return status
    return None


def sender_domain(sender: str) -> str | None:
    """The domain of the actual address, never of the display name: in
    `"hr@acme.example" <x@evil.example>` it's evil.example."""
    _name, address = parseaddr(sender)
    if address.count("@") != 1:
        return None
    domain = address.rsplit("@", 1)[1].lower()
    return domain if _DOMAIN.match(domain) else None


def domain_matches(sender: str, company_domain: str | None) -> bool:
    """`jobs.acme.example` matches `acme.example`; ATS domains (greenhouse,
    lever, workday...) never match on their own."""
    domain = sender_domain(sender)
    if not domain or not company_domain:
        return False
    company_domain = company_domain.lower().removeprefix("www.")
    return domain == company_domain or domain.endswith("." + company_domain)


def is_forward_move(current: str, proposed: str) -> bool:
    if current == proposed:
        return False
    if current in ("rejected", "offer"):
        return False
    return _ORDER.get(proposed, 0) >= _ORDER.get(current, 0)
