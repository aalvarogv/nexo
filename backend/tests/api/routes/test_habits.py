import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import Habit, HabitEntry, get_datetime_utc
from tests.utils.habit import create_random_habit


def test_create_boolean_habit(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"name": "Meditate", "type": "boolean"}
    response = client.post(
        f"{settings.API_V1_STR}/habits/", headers=superuser_token_headers, json=data
    )
    assert response.status_code == 200
    content = response.json()
    assert content["name"] == "Meditate"
    assert content["type"] == "boolean"
    assert content["is_archived"] is False
    assert "id" in content


def test_create_numeric_habit(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"name": "Walk", "type": "numeric", "target": 8000, "unit": "steps"}
    response = client.post(
        f"{settings.API_V1_STR}/habits/", headers=superuser_token_headers, json=data
    )
    assert response.status_code == 200
    content = response.json()
    assert content["target"] == 8000
    assert content["unit"] == "steps"


def test_create_numeric_habit_without_target_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"name": "Walk", "type": "numeric", "unit": "steps"}
    response = client.post(
        f"{settings.API_V1_STR}/habits/", headers=superuser_token_headers, json=data
    )
    assert response.status_code == 422


def test_create_boolean_habit_with_target_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"name": "Meditate", "type": "boolean", "target": 1}
    response = client.post(
        f"{settings.API_V1_STR}/habits/", headers=superuser_token_headers, json=data
    )
    assert response.status_code == 422


def test_read_habits_includes_progress_fields(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    response = client.get(
        f"{settings.API_V1_STR}/habits/", headers=superuser_token_headers
    )
    assert response.status_code == 200
    content = response.json()
    entry = next(item for item in content["data"] if item["id"] == str(habit.id))
    assert "current_streak" in entry
    assert "best_streak" in entry
    assert len(entry["recent_days"]) == 7


def test_read_habits_accepts_a_longer_history_window(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    response = client.get(
        f"{settings.API_V1_STR}/habits/",
        params={"days": 28},
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    entry = next(item for item in content["data"] if item["id"] == str(habit.id))
    assert len(entry["recent_days"]) == 28


def test_update_habit(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    response = client.patch(
        f"{settings.API_V1_STR}/habits/{habit.id}",
        headers=superuser_token_headers,
        json={"name": "Renamed", "is_archived": True},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["name"] == "Renamed"
    assert content["is_archived"] is True


def test_update_habit_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.patch(
        f"{settings.API_V1_STR}/habits/{uuid.uuid4()}",
        headers=superuser_token_headers,
        json={"name": "Renamed"},
    )
    assert response.status_code == 404


def test_update_habit_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    response = client.patch(
        f"{settings.API_V1_STR}/habits/{habit.id}",
        headers=normal_user_token_headers,
        json={"name": "Renamed"},
    )
    assert response.status_code == 403


def test_delete_habit(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    habit_id = habit.id
    response = client.delete(
        f"{settings.API_V1_STR}/habits/{habit_id}", headers=superuser_token_headers
    )
    assert response.status_code == 200
    db.expunge(habit)
    assert db.exec(select(Habit).where(Habit.id == habit_id)).first() is None


def test_delete_habit_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db)
    response = client.delete(
        f"{settings.API_V1_STR}/habits/{habit.id}", headers=normal_user_token_headers
    )
    assert response.status_code == 403


def test_check_in_boolean_habit(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="boolean")
    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"done": True},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["today"]["done"] is True
    assert content["current_streak"] == 1


def test_check_in_boolean_habit_without_done_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="boolean")
    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={},
    )
    assert response.status_code == 422


def test_check_in_numeric_habit_derives_done_from_target(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="numeric", target=8000, unit="steps")
    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"value": 9000},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["today"]["value"] == 9000
    assert content["today"]["done"] is True


def test_check_in_numeric_habit_below_target_is_not_done(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="numeric", target=8000, unit="steps")
    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"value": 3000},
    )
    assert response.status_code == 200
    assert response.json()["today"]["done"] is False


def test_check_in_overwrites_the_same_day_instead_of_duplicating(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="boolean")
    client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"done": False},
    )
    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"done": True},
    )
    assert response.status_code == 200
    assert response.json()["today"]["done"] is True

    today = get_datetime_utc().date()
    db.expire_all()
    entries = [e for e in habit.entries if e.date == today]
    assert len(entries) == 1


def test_check_in_computes_streak_across_consecutive_days(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    habit = create_random_habit(db, type="boolean")
    today = get_datetime_utc().date()
    db.add(HabitEntry(habit_id=habit.id, date=today - timedelta(days=1), done=True))
    db.add(HabitEntry(habit_id=habit.id, date=today - timedelta(days=2), done=True))
    db.commit()

    response = client.post(
        f"{settings.API_V1_STR}/habits/{habit.id}/check-in",
        headers=superuser_token_headers,
        json={"done": True},
    )
    assert response.status_code == 200
    assert response.json()["current_streak"] == 3
