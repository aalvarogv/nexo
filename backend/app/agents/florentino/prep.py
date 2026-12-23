"""Preparation pack for one application: a cover letter, answers to common
questions and the direct apply link. Built by code from the offer and the
match explanation — deterministic, no model, and it never quotes the CV.
Florentino never submits anything: the pack is for the owner to edit."""

from typing import Any

COMMON_QUESTIONS = (
    "Why do you want to work here?",
    "Why are you a good fit for this role?",
    "What are your salary expectations?",
    "When could you start?",
)


def build_prep_pack(
    *,
    role: str,
    company: str,
    link: str | None,
    matched: list[str],
    missing: list[str],
    news_points: list[str],
) -> dict[str, Any]:
    strengths = ", ".join(matched[:5]) if matched else "[your most relevant skills]"
    gap = f" I'm also keen to grow in {', '.join(missing[:2])}." if missing else ""
    letter = (
        f"Dear {company} hiring team,\n\n"
        f"I'm applying for the {role} position. My background covers {strengths}, "
        f"which match what the role asks for.{gap}\n\n"
        f"[One or two sentences about a project you're proud of.]\n\n"
        f"I'd welcome the chance to talk about how I could contribute.\n\n"
        f"Kind regards,\n[Your name]"
    )
    answers = {
        COMMON_QUESTIONS[0]: (
            f"[What draws you to {company}: its product, its team, its mission.]"
            + (f" A point to mention: {news_points[0]}" if news_points else "")
        ),
        COMMON_QUESTIONS[1]: f"The role asks for {strengths}; [one example for each].",
        COMMON_QUESTIONS[
            2
        ]: "[Your range — check the market for this role and city first.]",
        COMMON_QUESTIONS[3]: "[Your notice period or availability date.]",
    }
    return {
        "cover_letter": letter,
        "answers": [{"question": q, "answer": a} for q, a in answers.items()],
        "apply_link": link,
        "note": "Drafted by Florentino from the offer. Edit before using; nothing is sent.",
    }
