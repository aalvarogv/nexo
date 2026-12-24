"""Weekly content plan: which posts, on which days, from which inputs."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.agents.mourinho.drafting import build_draft, format_for
from app.agents.mourinho.sources import Candidate

# Tuesday–Thursday first: a steady few posts a week (knowledge: "cadence").
_DAY_OFFSETS = (1, 2, 3, 0, 4)
MAX_POSTS_PER_WEEK = 5


@dataclass
class PlannedPost:
    day: date
    time: str
    topic: str
    format: str
    source: str
    source_ref: Any
    theme: str | None
    draft: str
    # Frozen at planning time: what quality_issues()'s "no invented number"
    # check (and a later LLM rewrite) are allowed to draw numbers from.
    source_text: str
    # Set for task/habit_streak/github_event only: the post_source.source_id
    # to record once stored, so the same task, week's streak or GitHub
    # event isn't reused.
    dedup_key: str | None = None


def next_week_start(today: date) -> date:
    return today + timedelta(days=7 - today.weekday())


def settings_from(config: dict[str, Any]) -> tuple[int, str, list[str]]:
    posts = config.get("posts_per_week", 3)
    posts = posts if isinstance(posts, int) and 1 <= posts <= MAX_POSTS_PER_WEEK else 3
    time = config.get("post_time", "08:30")
    if not (
        isinstance(time, str)
        and len(time) == 5
        and time[2] == ":"
        and time.replace(":", "").isdigit()
    ):
        time = "08:30"
    themes = [t for t in config.get("themes", []) if isinstance(t, str) and t.strip()]
    # Florentino's target roles reveal that the owner is job hunting, so
    # they only become public themes if he opts in.
    roles = (
        [
            r
            for r in config.get("florentino_roles", [])
            if isinstance(r, str) and r.strip()
        ]
        if config.get("use_target_roles") is True
        else []
    )
    return posts, time, list(dict.fromkeys([*themes, *roles]))[:10]


def plan_week(
    week_start: date,
    config: dict[str, Any],
    answers: list[tuple[Any, str, str]],
    task_candidates: list[Candidate] | None = None,
    habit_candidates: list[Candidate] | None = None,
    github_candidates: list[Candidate] | None = None,
) -> list[PlannedPost]:
    """`answers` are (id, question_key, answer), oldest first — the
    richest, most personal source, so they fill slots first. Remaining
    slots draw from recently completed tasks, then habit streaks, then
    GitHub activity, then a generic idea from a theme."""
    posts_per_week, time, themes = settings_from(config)
    planned: list[PlannedPost] = []
    extra = [
        *(task_candidates or []),
        *(habit_candidates or []),
        *(github_candidates or []),
    ]
    for index in range(posts_per_week):
        day = week_start + timedelta(days=_DAY_OFFSETS[index])
        theme = themes[index % len(themes)] if themes else None
        if index < len(answers):
            answer_id, question_key, answer = answers[index]
            fmt = format_for(question_key, answer)
            planned.append(
                PlannedPost(
                    day=day,
                    time=time,
                    topic=f"From your check-in: {answer[:80]}",
                    format=fmt,
                    source="checkin",
                    source_ref=answer_id,
                    theme=theme,
                    draft=build_draft(fmt, answer, themes),
                    source_text=answer,
                )
            )
        elif index - len(answers) < len(extra):
            candidate = extra[index - len(answers)]
            planned.append(
                PlannedPost(
                    day=day,
                    time=time,
                    topic=candidate.topic,
                    format=candidate.format,
                    source=candidate.source,
                    source_ref=candidate.ref,
                    theme=theme,
                    draft=build_draft(candidate.format, candidate.text, themes),
                    source_text=candidate.text,
                    dedup_key=candidate.dedup_key,
                )
            )
        else:
            idea = (
                f"What I'm learning on the way to {theme} roles"
                if theme
                else "What I'm learning this week"
            )
            idea_text = (
                f"{idea}. [Answer today's check-in to turn this into your own story.]"
            )
            planned.append(
                PlannedPost(
                    day=day,
                    time=time,
                    topic=idea,
                    format="question",
                    source="idea",
                    source_ref=None,
                    theme=theme,
                    draft=build_draft("question", idea_text, themes),
                    source_text=idea_text,
                )
            )
    return planned
