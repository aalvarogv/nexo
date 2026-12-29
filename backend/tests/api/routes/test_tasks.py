import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.agents.models import MailMessage
from app.core.config import settings
from app.models import get_datetime_utc
from tests.utils.task import create_random_task
from tests.utils.utils import random_lower_string


def test_create_task(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "description": "Fighters"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert content["is_completed"] is False
    assert content["due_date"] is None
    assert content["priority"] == "medium"
    assert content["duration_minutes"] == 30
    assert "id" in content
    assert "owner_id" in content


def test_create_task_with_a_duration(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "duration_minutes": 90}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    assert response.json()["duration_minutes"] == 90


def test_create_task_with_an_out_of_range_duration_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "duration_minutes": 0}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 422


def test_create_task_with_a_priority(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "priority": "high"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    assert response.json()["priority"] == "high"


def test_create_task_with_an_unknown_priority_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "priority": "urgent"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 422


def test_create_task_with_a_life_area(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "life_area": "health"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    assert response.json()["life_area"] == "health"


def test_create_task_with_an_unknown_life_area_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "life_area": "fun"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 422


def test_create_task_with_due_date_and_time(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "due_date": "2026-12-24", "due_time": "18:30:00"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["due_date"] == data["due_date"]
    assert content["due_time"] == data["due_time"]


def test_create_task_with_due_time_but_no_due_date_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "due_time": "18:30:00"}
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "due_time requires a due_date"


def test_read_task(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.get(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == task.title
    assert content["description"] == task.description
    assert content["id"] == str(task.id)
    assert content["owner_id"] == str(task.owner_id)


def test_read_task_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/tasks/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Task not found"


def test_read_task_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.get(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_read_tasks(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    create_random_task(db)
    create_random_task(db)
    response = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert len(content["data"]) >= 2


def test_read_tasks_orders_by_due_date(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    later = create_random_task(db)
    sooner = create_random_task(db)
    no_due_date = create_random_task(db)
    client.put(
        f"{settings.API_V1_STR}/tasks/{later.id}",
        headers=superuser_token_headers,
        json={"due_date": "2099-12-31"},
    )
    client.put(
        f"{settings.API_V1_STR}/tasks/{sooner.id}",
        headers=superuser_token_headers,
        json={"due_date": "2099-01-01"},
    )

    response = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    )
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["data"]]
    assert ids.index(str(sooner.id)) < ids.index(str(later.id))
    assert ids.index(str(later.id)) < ids.index(str(no_due_date.id))


def test_read_tasks_filters_by_source_mail_id(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    mail = MailMessage(
        provider_message_id="<linked-task@example.com>",
        sender="ana@example.org",
        received_at=get_datetime_utc(),
        category="admin",
        confidence=0.9,
        summary="A bill to pay",
        llm_status="not_needed",
    )
    db.add(mail)
    db.commit()
    db.refresh(mail)

    linked = create_random_task(db)
    create_random_task(db)
    linked.source_mail_id = mail.id
    db.add(linked)
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"source_mail_id": str(mail.id)},
    )
    assert response.status_code == 200
    content = response.json()
    assert [item["id"] for item in content["data"]] == [str(linked.id)]


def test_read_tasks_filters_by_source_mail_id_with_no_match(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    create_random_task(db)

    response = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"source_mail_id": str(uuid.uuid4())},
    )
    assert response.status_code == 200
    assert response.json()["data"] == []


def test_update_task(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    data = {
        "title": "Updated title",
        "description": "Updated description",
        "is_completed": True,
    }
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert content["is_completed"] is True
    assert content["id"] == str(task.id)
    assert content["owner_id"] == str(task.owner_id)


def test_update_task_with_a_priority(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"priority": "low"},
    )
    assert response.status_code == 200
    assert response.json()["priority"] == "low"


def test_update_task_with_an_unknown_priority_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"priority": "urgent"},
    )
    assert response.status_code == 422


def test_update_task_setting_due_time_without_an_existing_due_date_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    assert task.due_date is None
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"due_time": "09:00:00"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "due_time requires a due_date"


def test_update_task_setting_due_time_alone_when_due_date_already_exists(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"due_date": "2026-12-24"},
    )
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"due_time": "09:00:00"},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["due_date"] == "2026-12-24"
    assert content["due_time"] == "09:00:00"


def test_update_task_clearing_due_date_while_due_time_still_set_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"due_date": "2026-12-24", "due_time": "09:00:00"},
    )
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"due_date": None},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "due_time requires a due_date"


def test_completing_a_task_sets_completed_at_and_uncompleting_it_clears_it(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)

    completed = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"is_completed": True},
    ).json()
    reopened = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"is_completed": False},
    ).json()

    assert completed["completed_at"] is not None
    assert reopened["completed_at"] is None


def test_update_task_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{uuid.uuid4()}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Task not found"


def test_update_task_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=normal_user_token_headers,
        json=data,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_delete_task(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.delete(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["message"] == "Task deleted successfully"


def test_delete_task_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.delete(
        f"{settings.API_V1_STR}/tasks/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Task not found"


def test_delete_task_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.delete(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_create_daily_recurring_task_creates_one_independent_task_per_date(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    title = random_lower_string()
    data = {
        "title": title,
        "due_date": "2026-12-24",
        "recurrence": {"frequency": "daily", "end_count": 3},
    }
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    first = response.json()
    assert first["due_date"] == "2026-12-24"
    assert first["recurrence_id"] is not None

    all_tasks = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    ).json()["data"]
    series = [t for t in all_tasks if t["title"] == title]
    assert sorted(t["due_date"] for t in series) == [
        "2026-12-24",
        "2026-12-25",
        "2026-12-26",
    ]
    assert all(t["recurrence_id"] == first["recurrence_id"] for t in series)
    assert all(t["is_completed"] is False for t in series)


def test_create_weekly_recurring_task_only_on_chosen_weekdays(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    title = random_lower_string()
    # 24 Dec 2026 is a Thursday; "mon" isn't due until the following Monday.
    data = {
        "title": title,
        "due_date": "2026-12-24",
        "recurrence": {
            "frequency": "weekly",
            "weekdays": "mon",
            "end_date": "2027-01-05",
        },
    }
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200

    all_tasks = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    ).json()["data"]
    series = sorted(t["due_date"] for t in all_tasks if t["title"] == title)
    assert series == ["2026-12-28", "2027-01-04"]


def test_completing_one_instance_of_a_recurring_task_leaves_the_others_untouched(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    title = random_lower_string()
    client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": title,
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily", "end_count": 2},
        },
    )
    all_tasks = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    ).json()["data"]
    series = [t for t in all_tasks if t["title"] == title]
    first_instance = next(t for t in series if t["due_date"] == "2026-12-24")
    second_instance = next(t for t in series if t["due_date"] == "2026-12-25")

    client.put(
        f"{settings.API_V1_STR}/tasks/{first_instance['id']}",
        headers=superuser_token_headers,
        json={"is_completed": True},
    )

    reread = client.get(
        f"{settings.API_V1_STR}/tasks/{second_instance['id']}",
        headers=superuser_token_headers,
    ).json()
    assert reread["is_completed"] is False


def test_recurrence_requires_a_due_date(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "recurrence": {"frequency": "daily", "end_count": 3},
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"] == "a recurring task needs a due_date to start from"
    )


def test_recurrence_rejects_both_end_date_and_end_count(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-12-24",
            "recurrence": {
                "frequency": "daily",
                "end_date": "2026-12-30",
                "end_count": 3,
            },
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"]
        == "recurrence needs exactly one of end_date or end_count"
    )


def test_recurrence_rejects_neither_end_date_nor_end_count(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily"},
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"]
        == "recurrence needs exactly one of end_date or end_count"
    )


def test_weekly_recurrence_requires_at_least_one_weekday(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "weekly", "end_count": 3},
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "weekly recurrence needs at least one weekday"


def test_daily_recurrence_rejects_weekdays(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily", "weekdays": "mon", "end_count": 3},
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "daily recurrence doesn't take weekdays"


def test_recurrence_end_date_before_start_due_date_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily", "end_date": "2026-12-01"},
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"]
        == "recurrence end_date can't be before its start due_date"
    )


def test_recurrence_end_date_far_enough_out_to_exceed_the_cap_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": random_lower_string(),
            "due_date": "2026-01-01",
            "recurrence": {"frequency": "daily", "end_date": "2028-01-01"},
        },
    )
    assert response.status_code == 422
    assert "more than 366 tasks" in response.json()["detail"]


def test_editing_this_instance_of_a_recurring_task_leaves_future_ones_unchanged(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    title = random_lower_string()
    client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": title,
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily", "end_count": 2},
        },
    )
    all_tasks = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    ).json()["data"]
    series = [t for t in all_tasks if t["title"] == title]
    first_instance = next(t for t in series if t["due_date"] == "2026-12-24")
    second_instance = next(t for t in series if t["due_date"] == "2026-12-25")

    client.put(
        f"{settings.API_V1_STR}/tasks/{first_instance['id']}",
        headers=superuser_token_headers,
        json={"title": "Renamed just this one", "apply_to": "this"},
    )

    reread_second = client.get(
        f"{settings.API_V1_STR}/tasks/{second_instance['id']}",
        headers=superuser_token_headers,
    ).json()
    assert reread_second["title"] == title


def test_editing_this_and_all_future_renames_every_sibling_due_on_or_after_it(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    title = random_lower_string()
    client.post(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        json={
            "title": title,
            "due_date": "2026-12-24",
            "recurrence": {"frequency": "daily", "end_count": 3},
        },
    )
    all_tasks = client.get(
        f"{settings.API_V1_STR}/tasks/",
        headers=superuser_token_headers,
        params={"limit": 1000},
    ).json()["data"]
    series = {t["due_date"]: t for t in all_tasks if t["title"] == title}

    client.put(
        f"{settings.API_V1_STR}/tasks/{series['2026-12-25']['id']}",
        headers=superuser_token_headers,
        json={
            "title": "Renamed",
            "due_time": "09:00:00",
            "is_completed": True,
            "apply_to": "future",
        },
    )

    reread_first = client.get(
        f"{settings.API_V1_STR}/tasks/{series['2026-12-24']['id']}",
        headers=superuser_token_headers,
    ).json()
    reread_third = client.get(
        f"{settings.API_V1_STR}/tasks/{series['2026-12-26']['id']}",
        headers=superuser_token_headers,
    ).json()

    # Before the edited instance: untouched.
    assert reread_first["title"] == title
    assert reread_first["due_time"] is None
    # On or after it: title and due_time propagate...
    assert reread_third["title"] == "Renamed"
    assert reread_third["due_time"] == "09:00:00"
    # ...but is_completed and due_date never do, even on the edited
    # instance's own future siblings.
    assert reread_third["is_completed"] is False
    assert reread_third["due_date"] == "2026-12-26"


def test_apply_to_future_is_a_no_op_on_a_task_without_a_recurrence(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    task = create_random_task(db)
    response = client.put(
        f"{settings.API_V1_STR}/tasks/{task.id}",
        headers=superuser_token_headers,
        json={"title": "Renamed", "apply_to": "future"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Renamed"
