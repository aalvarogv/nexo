"""Check-in questions: one a day on the Today screen, rotating by date.
The answers are the owner's own words and the main input for post ideas."""

from datetime import date

QUESTIONS: tuple[tuple[str, str], ...] = (
    ("win", "What did you get done this week that you're proud of?"),
    ("learned", "What did you learn recently that surprised you?"),
    ("setback", "What didn't go to plan, and what would you do differently?"),
    ("project", "What are you building right now, and why?"),
    ("tool", "Which tool or technique saved you time lately?"),
    ("advice", "What would you tell someone starting where you started?"),
    ("question", "What question are you trying to answer at the moment?"),
)


def question_for(day: date) -> tuple[str, str]:
    return QUESTIONS[day.toordinal() % len(QUESTIONS)]
