"""Mourinho's drafts: deterministic templates filled with the owner's own
check-in answer, then checked against the knowledge base. No model.

A draft is only ever text for the owner to edit and post himself: there is
no posting action anywhere (docs/agents/mourinho.md).
"""

import re
import unicodedata

POST_MAX_CHARS = 1300
HOOK_MAX_CHARS = 120
MAX_HASHTAGS = 3
ANSWER_MAX_CHARS = 1000

FORMATS = ("lesson", "win", "tip", "question")

# Which format an answer suits, from the question it answers; the answer's
# own wording can override it (a "win" answer that is really a setback).
_FORMAT_BY_QUESTION = {
    "win": "win",
    "project": "win",
    "learned": "lesson",
    "setback": "lesson",
    "tool": "tip",
    "advice": "tip",
    "question": "question",
}
_SETBACK_WORDS = re.compile(
    r"\b(failed|mistake|didn't work|went wrong|fallé|error|me equivoqué|no salió)\b",
    re.I,
)

_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
# Bounded quantifiers: these run on drafts the owner edits (no backtracking blow-up).
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}\.[\w.-]{1,63}")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,30}\d(?!\w)")
_SPACE = re.compile(r"\s+")
_BAIT = re.compile(
    r"\b(comment (yes|below)|like if|share if|tag a friend|follow me for|dale like|comenta sí)\b",
    re.I,
)
_HASHTAG = re.compile(r"(?<!\w)#\w+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def clean_answer(answer: str) -> str:
    """The answer goes into a public post draft: no links, addresses,
    phone numbers, hashtags or engagement bait, whatever the owner typed."""
    text = _URL.sub("", answer)
    # Hashtags come only from the owner's themes, never from the text, and
    # engagement bait never survives into a draft.
    text = _HASHTAG.sub("", text)
    text = _BAIT.sub("", text)
    text = _EMAIL.sub("[address removed]", text)
    text = _PHONE.sub("[number removed]", text)
    return _SPACE.sub(" ", text).strip()[:ANSWER_MAX_CHARS]


def format_for(question_key: str, answer: str) -> str:
    if _SETBACK_WORDS.search(answer):
        return "lesson"
    return _FORMAT_BY_QUESTION.get(question_key, "win")


def hashtag(theme: str) -> str | None:
    """ "Data Scientist" → "#DataScientist". Letters and digits only."""
    folded = unicodedata.normalize("NFKD", theme).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", folded)
    tag = "".join(w[:1].upper() + w[1:] for w in words)[:40]
    return f"#{tag}" if tag else None


def _split_first_sentence(text: str, limit: int) -> tuple[str, str]:
    """The hook (first sentence, truncated with an ellipsis to fit `limit`
    if needed) and whatever of `text` isn't shown in it — always the
    truncated-off tail of that sentence plus anything after it, computed
    from `text` itself rather than compared against the ellipsis-bearing
    hook, so a truncated hook's content is never also repeated in the
    body (the previous `text.startswith(hook)` check always failed once
    `hook` had its own "…" appended, repeating the whole answer there)."""
    split = re.split(r"(?<=[.!?])\s", text, maxsplit=1)
    sentence, after = split[0], split[1] if len(split) > 1 else ""
    if len(sentence) <= limit:
        return sentence, after
    cut = sentence[: limit - 1].rsplit(" ", 1)[0]
    rest = f"{sentence[len(cut) :]} {after}".strip() if after else sentence[len(cut) :]
    return cut + "…", rest.strip()


_OPENERS = {
    "lesson": "A lesson I didn't expect: ",
    "win": "Something I'm proud of: ",
    "tip": "A small thing that saves me time: ",
    "question": "A question I keep coming back to: ",
}


def build_draft(fmt: str, answer: str, themes: list[str]) -> str:
    text = clean_answer(answer)
    prefix = _OPENERS[fmt]
    hook, body = _split_first_sentence(text, HOOK_MAX_CHARS - len(prefix))
    tags = [t for t in (hashtag(theme) for theme in themes[:MAX_HASHTAGS]) if t]
    closing = {
        "lesson": "What's a mistake that taught you more than a success?",
        "win": "What are you working on this week?",
        "tip": "What would you add to this?",
        "question": "How would you approach it?",
    }[fmt]
    opener = prefix + hook
    parts = [opener]
    if body:
        parts.append(body)
    # Only nudge for a concrete detail when the answer doesn't already have
    # one — a number is the one kind reliably detectable without a model;
    # a name or result isn't, so this only ever suppresses the nudge, never
    # wrongly shows it as missing when one slipped past this check.
    if not _NUMBER.search(text):
        parts.append(
            "[Add one concrete detail: a number, a result, a name you may mention.]"
        )
    parts.append(closing)
    if tags:
        parts.append(" ".join(tags))
    draft = "\n\n".join(parts)
    if len(draft) > POST_MAX_CHARS and body:
        keep = max(0, POST_MAX_CHARS - (len(draft) - len(body)) - 1)
        draft = draft.replace(body, body[:keep].rsplit(" ", 1)[0] + "…", 1)
    return draft


def quality_issues(draft: str, source_text: str = "") -> list[str]:
    """Checks from the knowledge base. An empty list means the draft passes."""
    issues = []
    if len(draft) > POST_MAX_CHARS:
        issues.append(f"longer than {POST_MAX_CHARS} characters")
    first_line = draft.split("\n", 1)[0]
    if len(first_line) > HOOK_MAX_CHARS:
        issues.append(f"first line longer than {HOOK_MAX_CHARS} characters")
    if len(_HASHTAG.findall(draft)) > MAX_HASHTAGS:
        issues.append(f"more than {MAX_HASHTAGS} hashtags")
    if _BAIT.search(draft):
        issues.append("engagement bait")
    if _EMAIL.search(draft) or _PHONE.search(draft) or _URL.search(draft):
        issues.append("contains a link, address or phone number")
    # Numbers must come from what the owner wrote, never be made up.
    invented = set(_NUMBER.findall(draft)) - set(_NUMBER.findall(source_text))
    if invented:
        issues.append("numbers not in the owner's own answer")
    return issues
