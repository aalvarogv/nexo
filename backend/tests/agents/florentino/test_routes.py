from collections.abc import Generator
from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents.core.llm import claim_next_llm_job
from app.agents.core.runner import run_agent
from app.agents.models import Agent, CandidateDocument, JobOffer
from app.core.config import settings
from app.models import Task, get_datetime_utc

from .conftest import live

URL = f"{settings.API_V1_STR}/agents/florentino"


def _minimal_pdf(text: str) -> bytes:
    """Builds the smallest PDF `pypdf` can extract `text` back out of —
    no PDF-writing library in this project to generate one with."""
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]"
        b"/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    stream = f"BT /F1 24 Tf 10 100 Td ({text}) Tj ET".encode()
    objects.append(
        b"<</Length "
        + str(len(stream)).encode()
        + b">>\nstream\n"
        + stream
        + b"\nendstream"
    )
    out = BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj".encode() + b"\n" + obj + b"\nendobj\n")
    xref_offset = out.tell()
    n = len(objects) + 1
    out.write(f"xref\n0 {n}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer<</Size {n}/Root 1 0 R>>\n".encode())
    out.write(f"startxref\n{xref_offset}\n%%EOF".encode())
    return out.getvalue()


@pytest.fixture
def offers(db: Session, florentino: Agent) -> Generator[list[JobOffer]]:
    live(db, florentino)
    run_agent(db, florentino, trigger="manual")
    yield list(db.exec(select(JobOffer)).all())


def test_every_endpoint_is_superuser_only(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    for path in ("/offers", "/applications", "/cv", "/profile", "/applications/stats"):
        response = client.get(URL + path, headers=normal_user_token_headers)
        assert response.status_code == 403, path


@pytest.mark.usefixtures("offers")
def test_offers_are_listed_best_first_and_filterable(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(f"{URL}/offers", headers=superuser_token_headers)
    data = response.json()["data"]

    assert response.status_code == 200
    assert [o["fit_score"] for o in data] == sorted(
        (o["fit_score"] for o in data), reverse=True
    )
    discarded = client.get(
        f"{URL}/offers", params={"status": "discarded"}, headers=superuser_token_headers
    ).json()
    assert all(o["status"] == "discarded" for o in discarded["data"])
    assert (
        client.get(
            f"{URL}/offers", params={"status": "bogus"}, headers=superuser_token_headers
        ).status_code
        == 422
    )


def test_tracking_an_offer_creates_an_application_with_a_prep_pack(
    client: TestClient, superuser_token_headers: dict[str, str], offers: list[JobOffer]
) -> None:
    offer = next(o for o in offers if o.status == "new")

    response = client.post(
        f"{URL}/offers/{offer.id}/track", headers=superuser_token_headers
    )
    application = response.json()

    assert response.status_code == 200
    assert application["status"] == "saved"
    assert application["prep_pack"]["apply_link"] == offer.url
    assert offer.company in application["prep_pack"]["cover_letter"]
    assert len(application["prep_pack"]["answers"]) == 4
    again = client.post(
        f"{URL}/offers/{offer.id}/track", headers=superuser_token_headers
    )
    assert again.status_code == 409

    brief = client.get(
        f"{URL}/applications/{application['id']}/brief", headers=superuser_token_headers
    ).json()
    assert brief["company"] == offer.company
    assert brief["news"] or brief["news_note"].startswith("No relevant news")
    assert brief["news_source"] == "mock"


def test_tracking_an_offer_with_cached_cv_facts_queues_a_cover_letter(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    offers: list[JobOffer],
    db: Session,
) -> None:
    db.add(
        CandidateDocument(
            kind="cv",
            filename="cv.txt",
            content="...",
            facts={"facts": [{"id": "F1", "fact": "5 years of Python"}]},
        )
    )
    db.commit()
    offer = next(o for o in offers if o.status == "new")

    response = client.post(
        f"{URL}/offers/{offer.id}/track", headers=superuser_token_headers
    )

    assert response.status_code == 200
    assert response.json()["prep_pack"]["cover_letter_status"] == "pending"
    job = claim_next_llm_job(db)
    assert job is not None
    assert job.purpose == "florentino_cover_letter"


@pytest.mark.usefixtures("florentino")
def test_application_crud_and_stats(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    created = client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "Datos Sur", "role": "Data Analyst", "status": "applied"},
    ).json()
    client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "Panel Norte", "role": "Data Analyst"},
    )

    patched = client.patch(
        f"{URL}/applications/{created['id']}",
        headers=superuser_token_headers,
        json={"status": "interview", "notes": "Call on Monday"},
    ).json()
    stats = client.get(
        f"{URL}/applications/stats", headers=superuser_token_headers
    ).json()
    filtered = client.get(
        f"{URL}/applications",
        params={"company": "datos"},
        headers=superuser_token_headers,
    ).json()

    assert patched["status"] == "interview"
    assert stats["by_status"]["interview"] == 1 and stats["by_status"]["saved"] == 1
    assert stats["response_rate"] == 1.0
    assert filtered["count"] == 1
    bad = client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "X", "role": "Y", "link": "javascript:alert(1)"},
    )
    assert bad.status_code == 422
    deleted = client.delete(
        f"{URL}/applications/{created['id']}", headers=superuser_token_headers
    )
    assert deleted.status_code == 200


@pytest.mark.usefixtures("florentino")
def test_the_cv_is_stored_but_its_text_never_comes_back(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    text = "Synthetic CV. Python, SQL, pandas."

    response = client.put(
        f"{URL}/cv",
        headers=superuser_token_headers,
        json={"filename": "cv.txt", "content": text},
    )
    meta = client.get(f"{URL}/cv", headers=superuser_token_headers)

    assert response.status_code == 200
    assert text not in response.text and text not in meta.text
    assert meta.json()["characters"] == len(text)
    assert db.exec(select(CandidateDocument)).one().content == text
    client.delete(f"{URL}/cv", headers=superuser_token_headers)
    assert client.get(f"{URL}/cv", headers=superuser_token_headers).json() is None


@pytest.mark.usefixtures("florentino")
def test_uploading_the_cv_queues_a_local_cv_facts_job(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    client.put(
        f"{URL}/cv",
        headers=superuser_token_headers,
        json={"filename": "cv.txt", "content": "Python, SQL."},
    )

    job = claim_next_llm_job(db)
    assert job is not None
    assert job.purpose == "florentino_cv_facts"


@pytest.mark.usefixtures("florentino")
def test_a_pdf_cv_is_parsed_locally_with_pypdf(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    pdf = _minimal_pdf("Python SQL pandas")

    response = client.put(
        f"{URL}/cv/pdf",
        headers=superuser_token_headers,
        files={"file": ("cv.pdf", pdf, "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["filename"] == "cv.pdf"
    assert db.exec(select(CandidateDocument)).one().content == "Python SQL pandas"


@pytest.mark.usefixtures("florentino")
def test_a_non_pdf_upload_to_the_pdf_endpoint_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.put(
        f"{URL}/cv/pdf",
        headers=superuser_token_headers,
        files={"file": ("cv.txt", b"not a pdf", "text/plain")},
    )

    assert response.status_code == 422


@pytest.mark.usefixtures("florentino")
def test_a_pdf_with_no_extractable_text_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    blank = _minimal_pdf("")

    response = client.put(
        f"{URL}/cv/pdf",
        headers=superuser_token_headers,
        files={"file": ("cv.pdf", blank, "application/pdf")},
    )

    assert response.status_code == 422
    assert "scanned image" in response.json()["detail"]


@pytest.mark.usefixtures("florentino")
def test_the_profile_is_validated(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    good = {"roles": ["data analyst"], "locations": ["Málaga"], "min_score": 60}

    saved = client.put(f"{URL}/profile", headers=superuser_token_headers, json=good)
    unknown = client.put(
        f"{URL}/profile", headers=superuser_token_headers, json={"x": 1}
    )
    too_high = client.put(
        f"{URL}/profile", headers=superuser_token_headers, json={"min_score": 101}
    )

    assert saved.status_code == 200 and saved.json()["min_score"] == 60
    assert client.get(f"{URL}/profile", headers=superuser_token_headers).json()[
        "roles"
    ] == ["data analyst"]
    assert unknown.status_code == 422 and too_high.status_code == 422


@pytest.mark.usefixtures("florentino")
def test_saving_the_profile_sends_target_roles_to_mourinho(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    from app.agents.core.messaging import fetch_unconsumed_messages

    mourinho = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    before = len(fetch_unconsumed_messages(db, mourinho, "target_roles"))

    client.put(
        f"{URL}/profile",
        headers=superuser_token_headers,
        json={"roles": ["Data Scientist"]},
    )

    messages = fetch_unconsumed_messages(db, mourinho, "target_roles")
    assert len(messages) == before + 1
    assert messages[-1].payload == {"roles": ["Data Scientist"]}


def test_needs_followup_after_seven_days_of_silence(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    created = client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "Quiet Co", "role": "Analyst", "status": "applied"},
    ).json()
    assert created["needs_followup"] is False

    old = get_datetime_utc() - timedelta(days=8)
    client.patch(
        f"{URL}/applications/{created['id']}",
        headers=superuser_token_headers,
        json={"applied_at": old.isoformat()},
    )
    overdue = client.get(
        f"{URL}/applications/{created['id']}", headers=superuser_token_headers
    ).json()
    assert overdue["needs_followup"] is True

    snoozed = client.post(
        f"{URL}/applications/{created['id']}/snooze-followup",
        headers=superuser_token_headers,
    ).json()
    assert snoozed["needs_followup"] is False


def test_followup_task_is_created_once_and_linked_back(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    created = client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "Slow SA", "role": "Engineer", "status": "applied"},
    ).json()

    client.post(
        f"{URL}/applications/{created['id']}/followup-task",
        headers=superuser_token_headers,
    )
    client.post(
        f"{URL}/applications/{created['id']}/followup-task",
        headers=superuser_token_headers,
    )

    tasks = db.exec(
        select(Task).where(Task.source_application_id == created["id"])
    ).all()
    assert len(tasks) == 1
    assert "Slow SA" in tasks[0].title and "Engineer" in tasks[0].title
    assert tasks[0].life_area == "work"


def test_draft_followup_is_deterministic_and_mentions_the_role(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    created = client.post(
        f"{URL}/applications",
        headers=superuser_token_headers,
        json={"company": "Acme", "role": "Data Analyst", "status": "applied"},
    ).json()
    draft = client.post(
        f"{URL}/applications/{created['id']}/draft-followup",
        headers=superuser_token_headers,
    ).json()
    assert "Data Analyst" in draft["draft"] and "Acme" in draft["draft"]


def test_skills_demand_reads_matched_and_missing_from_fit_explanation(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    offer = JobOffer(
        source_key="test:skills-demand",
        source="mock",
        title="Data Analyst",
        company="Acme",
        description="",
        fit_score=70,
        fit_explanation={"matched": ["SQL"], "missing": ["Airflow"], "reasons": []},
        status="shortlisted",
    )
    db.add(offer)
    db.commit()

    body = client.get(f"{URL}/skills-demand", headers=superuser_token_headers).json()
    by_skill = {item["skill"].lower(): item for item in body["data"]}
    assert by_skill["sql"]["on_cv"] is True
    assert by_skill["airflow"]["on_cv"] is False
    assert by_skill["sql"]["offers_pct"] == 100
    assert by_skill["sql"]["count"] == 1
    # Counted_offers lets the frontend show "1 of 1 tracked offer" instead
    # of a misleadingly confident "100% of offers" from a single data point.
    assert body["counted_offers"] == 1
