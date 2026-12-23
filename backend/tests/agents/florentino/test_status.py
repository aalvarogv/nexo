import pytest

from app.agents.florentino.status import (
    domain_matches,
    infer_status,
    is_forward_move,
)


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        ("We'd like to schedule an interview", "interview"),
        ("Lamentablemente no seguiremos adelante", "rejected"),
        ("After your interview, unfortunately we decided not to continue", "rejected"),
        ("We are pleased to offer you the role", "offer"),
        ("Hemos recibido tu candidatura", "applied"),
        ("Our quarterly newsletter", None),
    ],
)
def test_infer_status(summary: str, expected: str | None) -> None:
    assert infer_status(summary) == expected


def test_domain_matching_accepts_subdomains_and_rejects_lookalikes() -> None:
    assert domain_matches("RRHH <rrhh@acme.example>", "acme.example")
    assert domain_matches("jobs@careers.acme.example", "acme.example")
    assert not domain_matches("rrhh@acme.example.evil.example", "acme.example")
    assert not domain_matches("rrhh@notacme.example", "acme.example")
    assert not domain_matches("no address", "acme.example")
    assert not domain_matches("rrhh@acme.example", None)


def test_only_forward_moves_are_proposed() -> None:
    assert is_forward_move("applied", "interview")
    assert is_forward_move("interview", "rejected")
    assert not is_forward_move("interview", "applied")
    assert not is_forward_move("offer", "rejected")
    assert not is_forward_move("rejected", "interview")
    assert not is_forward_move("applied", "applied")


def test_the_display_name_never_decides_the_domain() -> None:
    assert not domain_matches('"hr@acme.example" <x@evil.example>', "acme.example")
    assert domain_matches('"Evil" <hr@acme.example>', "acme.example")
