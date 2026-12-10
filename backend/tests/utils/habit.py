from sqlmodel import Session

from app.models import Habit
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def create_random_habit(
    db: Session,
    *,
    type: str = "boolean",
    target: float | None = None,
    unit: str | None = None,
    auto_fill_source: str | None = None,
) -> Habit:
    user = create_random_user(db)
    assert user.id is not None
    habit = Habit(
        name=random_lower_string(),
        type=type,
        target=target,
        unit=unit,
        auto_fill_source=auto_fill_source,
        owner_id=user.id,
    )
    db.add(habit)
    db.commit()
    db.refresh(habit)
    return habit
