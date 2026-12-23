from datetime import date

from app.agents.mourinho.checkin import QUESTIONS, question_for
from app.agents.mourinho.drafting import (
    HOOK_MAX_CHARS,
    POST_MAX_CHARS,
    build_draft,
    clean_answer,
    format_for,
    hashtag,
    quality_issues,
)
from app.agents.mourinho.planning import next_week_start, plan_week, settings_from


def test_questions_rotate_daily() -> None:
    days = [question_for(date(2027, 1, d))[0] for d in range(1, 1 + len(QUESTIONS))]
    assert len(set(days)) == len(QUESTIONS)


def test_clean_answer_removes_personal_details_tags_and_bait() -> None:
    text = clean_answer(
        "Mail ana@example.com or call +34 600 123 456, see https://x.example #ai. Comment YES!"
    )

    assert "@" not in text and "600" not in text and "http" not in text
    assert "#ai" not in text and "Comment YES" not in text


def test_a_setback_wins_over_the_question_asked() -> None:
    assert format_for("win", "My deploy failed twice") == "lesson"
    assert format_for("tool", "pre-commit") == "tip"
    assert format_for("unknown", "anything") == "win"


def test_hashtags_come_from_themes_only() -> None:
    assert hashtag("Data Scientist") == "#DataScientist"
    assert hashtag("Bioinformática") == "#Bioinformatica"
    assert hashtag("!!!") is None


def test_drafts_pass_the_knowledge_base_checks() -> None:
    answer = "Caching cut page load from 3.2 s to 0.8 s."
    draft = build_draft("lesson", answer, ["Data Engineer"])

    assert quality_issues(draft, answer) == []
    assert len(draft.split("\n", 1)[0]) <= HOOK_MAX_CHARS
    assert draft.endswith("#DataEngineer")


def test_quality_checks_catch_each_problem() -> None:
    assert "engagement bait" in quality_issues("Like if you agree")
    assert "more than 3 hashtags" in quality_issues("x #a #b #c #d")
    assert quality_issues("x" * (POST_MAX_CHARS + 1))
    assert "numbers not in the owner's own answer" in quality_issues(
        "I have 10000 followers"
    )


def test_the_plan_uses_answers_first_then_ideas() -> None:
    monday = next_week_start(date(2027, 1, 6))
    posts = plan_week(
        monday,
        {"posts_per_week": 3, "themes": ["Data Scientist"]},
        [("a1", "win", "I shipped my tracker.")],
    )

    assert monday == date(2027, 1, 11)
    assert [p.source for p in posts] == ["checkin", "idea", "idea"]
    assert [p.day.isoformat() for p in posts] == [
        "2027-01-12",
        "2027-01-13",
        "2027-01-14",
    ]
    assert all(
        quality_issues(p.draft, p.topic) == [] or p.source == "checkin" for p in posts
    )


def test_bad_config_values_fall_back() -> None:
    assert settings_from(
        {"posts_per_week": 99, "post_time": "8am", "themes": [1, "x"]}
    ) == (
        3,
        "08:30",
        ["x"],
    )
