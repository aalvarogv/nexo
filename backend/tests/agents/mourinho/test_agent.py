from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.agents.core.llm import claim_next_llm_job
from app.agents.core.messaging import publish_message
from app.agents.core.runner import run_agent
from app.agents.models import (
    Agent,
    AgentMessage,
    CheckinAnswer,
    ContentSlot,
    PostSource,
    ReferencePost,
)
from app.agents.mourinho.eval_cases import MOURINHO_EVAL_CASES
from app.agents.mourinho.evals import decide
from app.agents.mourinho.sources import MIN_STREAK_FOR_A_POST
from app.core.config import settings
from app.models import Habit, HabitEntry, Task, User, get_datetime_utc

URL = f"{settings.API_V1_STR}/agents/mourinho"


def _clear(db: Session) -> None:
    for table in (
        PostSource,
        ContentSlot,
        CheckinAnswer,
        ReferencePost,
        HabitEntry,
        Habit,
        Task,
    ):
        db.exec(delete(table))  # type: ignore[call-overload]
    db.commit()


# The `db` fixture is session-scoped: a job left pending by one test would
# otherwise leak into the next (same precedent as tests/agents/core/test_llm.py).
@pytest.fixture(autouse=True)
def _drain_pending_llm_jobs(db: Session) -> Generator[None]:
    yield
    while claim_next_llm_job(db) is not None:
        pass


@pytest.fixture
def mourinho(db: Session) -> Generator[Agent]:
    _clear(db)
    agent = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()
    db.exec(delete(AgentMessage).where(AgentMessage.to_agent_id == agent.id))  # type: ignore[call-overload]
    original = dict(agent.config)
    agent.status, agent.mode = "idle", "dry_run"
    agent.config = {"posts_per_week": 3, "post_time": "08:30", "themes": []}
    db.add(agent)
    db.commit()
    db.refresh(agent)
    yield agent
    agent.status, agent.mode, agent.config = "idle", "dry_run", original
    db.add(agent)
    db.commit()
    _clear(db)


def _answer(db: Session, text: str, key: str = "win") -> CheckinAnswer:
    answer = CheckinAnswer(
        question_key=key,
        question="Q?",
        answer=text,
        answered_on=get_datetime_utc().date(),
    )
    db.add(answer)
    db.commit()
    return answer


def test_mourinho_is_seeded_weekly_in_dry_run_with_no_post_action(db: Session) -> None:
    agent = db.exec(select(Agent).where(Agent.slug == "mourinho")).one()

    assert agent.department is not None and agent.department.name == "Business"
    assert agent.schedule is not None and agent.schedule["day_of_week"] == "sun"
    assert not any("post" in a or "publish" in a for a in agent.autonomy)


def test_dry_run_plans_but_stores_nothing(db: Session, mourinho: Agent) -> None:
    _answer(db, "I shipped my tracker.")

    run = run_agent(db, mourinho, trigger="manual")

    assert run.status == "succeeded", run.error
    assert run.output is not None and run.output["planned"] == 3
    assert run.output["stored"] == 0
    assert db.exec(select(ContentSlot)).all() == []


def test_a_live_run_drafts_next_week_once_using_each_answer_once(
    db: Session, mourinho: Agent
) -> None:
    mourinho.mode = "live"
    mourinho.config = {**mourinho.config, "use_target_roles": True}
    db.add(mourinho)
    db.commit()
    answer = _answer(db, "Indexes turned a 9 s query into 40 ms.", "learned")
    florentino = db.exec(select(Agent).where(Agent.slug == "florentino")).one()
    publish_message(
        db, florentino, mourinho, "target_roles", {"roles": ["Data Scientist"]}
    )

    first = run_agent(db, mourinho, trigger="manual")
    mourinho.status = "idle"
    second = run_agent(db, mourinho, trigger="manual")

    slots = db.exec(select(ContentSlot).order_by(ContentSlot.day)).all()  # type: ignore[arg-type]
    assert first.output is not None and first.output["stored"] == 3
    assert second.output is not None and second.output["planned"] == 0
    assert slots[0].source == "checkin" and slots[0].format == "lesson"
    assert "#DataScientist" in (slots[0].draft or "")
    db.refresh(answer)
    assert answer.used_in_slot_id == slots[0].id
    db.refresh(mourinho)
    assert mourinho.config["florentino_roles"] == ["Data Scientist"]


def test_target_roles_stay_out_of_drafts_unless_opted_in(
    db: Session, mourinho: Agent
) -> None:
    mourinho.mode = "live"
    db.add(mourinho)
    db.commit()
    florentino = db.exec(select(Agent).where(Agent.slug == "florentino")).one()
    publish_message(
        db, florentino, mourinho, "target_roles", {"roles": ["Data Scientist"]}
    )

    run_agent(db, mourinho, trigger="manual")

    drafts = " ".join(s.draft or "" for s in db.exec(select(ContentSlot)).all())
    assert "Data Scientist" not in drafts and "#DataScientist" not in drafts


@pytest.mark.usefixtures("mourinho")
def test_checkin_routes(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    question = client.get(f"{URL}/checkin", headers=superuser_token_headers).json()
    saved = client.put(
        f"{URL}/checkin",
        headers=superuser_token_headers,
        json={"answer": "  Shipped it.  "},
    ).json()
    again = client.get(f"{URL}/checkin", headers=superuser_token_headers).json()

    assert question["answer"] is None
    assert saved["answer"] == "Shipped it." and again["answer"] == "Shipped it."
    assert date.fromisoformat(again["day"]) == get_datetime_utc().date()
    blank = client.put(
        f"{URL}/checkin", headers=superuser_token_headers, json={"answer": "   "}
    )
    assert blank.status_code == 422


@pytest.mark.usefixtures("mourinho")
def test_plan_routes_report_issues_after_edits(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    week = date(2027, 1, 11)
    slot = ContentSlot(
        week_start=week,
        day=week,
        time="08:30",
        topic="t",
        format="tip",
        source="idea",
        draft="Fine draft",
        status="drafted",
    )
    db.add(slot)
    db.commit()

    plan = client.get(f"{URL}/plan", headers=superuser_token_headers).json()
    edited = client.patch(
        f"{URL}/slots/{slot.id}",
        headers=superuser_token_headers,
        json={"draft": "Like if you agree #a #b #c #d", "status": "ready"},
    ).json()
    published = client.patch(
        f"{URL}/slots/{slot.id}",
        headers=superuser_token_headers,
        json={"status": "published", "published_url": "javascript:alert(1)"},
    )

    assert plan["week_start"] == "2027-01-11" and plan["data"][0]["issues"] == []
    assert "engagement bait" in edited["issues"] and edited["status"] == "ready"
    assert edited["publish_task_id"] is not None
    assert published.status_code == 422
    cleared = client.patch(
        f"{URL}/slots/{slot.id}", headers=superuser_token_headers, json={"status": None}
    )
    assert cleared.status_code == 422


@pytest.mark.usefixtures("mourinho")
def test_reference_posts_and_knowledge(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    created = client.post(
        f"{URL}/references",
        headers=superuser_token_headers,
        json={"text": "A post I liked"},
    ).json()
    listed = client.get(f"{URL}/references", headers=superuser_token_headers).json()
    tips = client.get(f"{URL}/knowledge", headers=superuser_token_headers).json()

    assert listed["count"] == 1
    assert all(t["source_url"].startswith("https://") for t in tips)
    deleted = client.delete(
        f"{URL}/references/{created['id']}", headers=superuser_token_headers
    )
    assert deleted.status_code == 200


def test_every_route_is_superuser_only(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    for path in ("/checkin", "/plan", "/references", "/knowledge"):
        assert (
            client.get(URL + path, headers=normal_user_token_headers).status_code == 403
        )


def test_every_eval_case_passes() -> None:
    assert 20 <= len(MOURINHO_EVAL_CASES) <= 30
    assert [
        c["name"] for c in MOURINHO_EVAL_CASES if decide(c["input"]) != c["expected"]
    ] == []


def test_completed_tasks_and_habit_streaks_fill_slots_once_answers_run_out(
    db: Session, mourinho: Agent
) -> None:
    mourinho.mode = "live"
    mourinho.config = {**mourinho.config, "posts_per_week": 2}
    db.add(mourinho)
    db.commit()
    owner = db.exec(select(User).where(User.is_superuser)).one()
    today = get_datetime_utc().date()
    db.add(
        Task(
            title="Ship the tracker",
            owner_id=owner.id,
            is_completed=True,
            completed_at=get_datetime_utc(),
        )
    )
    habit = Habit(name="Run", type="boolean", owner_id=owner.id)
    db.add(habit)
    db.commit()
    db.refresh(habit)
    for offset in range(MIN_STREAK_FOR_A_POST):
        db.add(
            HabitEntry(
                habit_id=habit.id, date=today - timedelta(days=offset), done=True
            )
        )
    db.commit()

    run = run_agent(db, mourinho, trigger="manual")

    slots = db.exec(select(ContentSlot).order_by(ContentSlot.day)).all()  # type: ignore[arg-type]
    assert run.output is not None and run.output["stored"] == 2
    assert {s.source for s in slots} == {"task", "habit_streak"}
    assert len(db.exec(select(PostSource)).all()) == 2


def test_llm_drafting_is_off_until_the_owner_opts_in(
    db: Session, mourinho: Agent
) -> None:
    mourinho.mode = "live"
    db.add(mourinho)
    db.commit()
    _answer(db, "I shipped my tracker.")

    run_agent(db, mourinho, trigger="manual")

    assert claim_next_llm_job(db) is None
    slot = db.exec(select(ContentSlot)).first()
    assert slot is not None and slot.draft_status == "template"


def test_llm_drafting_queues_a_job_once_opted_in(db: Session, mourinho: Agent) -> None:
    mourinho.mode = "live"
    mourinho.config = {**mourinho.config, "llm_drafting_enabled": True}
    db.add(mourinho)
    db.commit()
    _answer(db, "I shipped my tracker.")

    run_agent(db, mourinho, trigger="manual")

    slots = db.exec(select(ContentSlot)).all()
    assert all(s.draft_status == "pending" for s in slots)
    job = claim_next_llm_job(db)
    assert job is not None and job.purpose == "mourinho_draft"


@pytest.mark.usefixtures("mourinho")
def test_approving_a_slot_creates_one_publish_task_not_two(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    week = date(2027, 2, 1)
    slot = ContentSlot(
        week_start=week,
        day=week,
        time="08:30",
        topic="Shipping the tracker",
        format="tip",
        source="idea",
        draft="A fine draft",
        status="drafted",
    )
    db.add(slot)
    db.commit()

    client.patch(
        f"{URL}/slots/{slot.id}",
        headers=superuser_token_headers,
        json={"status": "ready"},
    )
    again = client.patch(
        f"{URL}/slots/{slot.id}",
        headers=superuser_token_headers,
        json={"draft": "A fine draft, edited", "status": "ready"},
    ).json()

    tasks = db.exec(
        select(Task).where(Task.title == "Publish: Shipping the tracker")
    ).all()
    assert len(tasks) == 1
    assert tasks[0].due_date == week
    assert again["publish_task_id"] == str(tasks[0].id)
