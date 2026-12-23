from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.agents.core.runner import run_agent
from app.agents.models import Agent, CandidateDocument, JobOffer
from app.core.config import settings

from .conftest import live

URL = f"{settings.API_V1_STR}/agents/florentino"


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
