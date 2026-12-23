"""Florentino's deterministic filter and fit score (no model).

The owner's requirements profile lives in the agent's config (editable in
the UI); the CV is uploaded text. Both stay in-process: matching is keyword
overlap, so the CV never goes to any model, hosted or local.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.agents.florentino.extraction import OfferRequirements

# Seniority words in a title or description, mapped to a level. An offer
# above the profile's level is filtered out, not just scored lower.
_SENIORITY = (
    (re.compile(r"\b(intern|internship|prácticas|becario|beca)\b", re.I), 0),
    (re.compile(r"\b(junior|jr\.?|graduate|trainee|entry)\b", re.I), 1),
    (re.compile(r"\b(senior|sr\.?|lead|principal|staff|head of)\b", re.I), 3),
)
_LEVELS = {"intern": 0, "junior": 1, "mid": 2, "senior": 3}
_YEARS = re.compile(r"\b(\d{1,2})\+?\s*(?:years|años)\b", re.I)
_WORD = re.compile(r"[a-záéíóúñü0-9+#.]+", re.I)


@dataclass
class Profile:
    roles: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    remote_ok: bool = True
    keywords: list[str] = field(default_factory=list)
    seniority: str = "junior"
    excluded_companies: list[str] = field(default_factory=list)
    min_score: int = 50

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> Profile:
        raw = config.get("profile") if isinstance(config.get("profile"), dict) else {}
        assert isinstance(raw, dict)

        def strings(key: str) -> list[str]:
            value = raw.get(key, [])
            return (
                [v.strip() for v in value if isinstance(v, str) and v.strip()]
                if isinstance(value, list)
                else []
            )

        seniority = raw.get("seniority", "junior")
        min_score = raw.get("min_score", 50)
        return cls(
            roles=strings("roles"),
            locations=strings("locations"),
            remote_ok=bool(raw.get("remote_ok", True)),
            keywords=strings("keywords"),
            seniority=seniority if seniority in _LEVELS else "junior",
            excluded_companies=strings("excluded_companies"),
            min_score=min_score
            if isinstance(min_score, int) and 0 <= min_score <= 100
            else 50,
        )


@dataclass
class Match:
    passes: bool
    score: int
    matched: list[str]
    missing: list[str]
    reasons: list[str]

    def explanation(self) -> dict[str, Any]:
        return {
            "matched": self.matched,
            "missing": self.missing,
            "reasons": self.reasons,
        }


def _contains(text: str, term: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(term.lower()) + r"(?!\w)", text) is not None


def offer_level(title: str, description: str) -> int | None:
    for pattern, level in _SENIORITY:
        if pattern.search(title):
            return level
    years = [int(y) for y in _YEARS.findall(description)]
    if years:
        top = max(years)
        return 3 if top >= 5 else 2 if top >= 3 else 1
    return None


def match_offer(
    *,
    title: str,
    company: str,
    location: str | None,
    remote: bool,
    description: str,
    profile: Profile,
    cv_text: str = "",
    extracted: OfferRequirements | None = None,
) -> Match:
    """Filter first (any failed rule → passes=False, with the reason),
    then score 0-100, computed here either way — `extracted` only ever
    changes which terms feed the score, never who computes it:

    - Without it: role match 35, keywords 40 (share of the profile's
      keywords found), CV overlap 25 (share of the offer's skill words,
      from a fixed vocabulary, the CV also mentions).
    - With it (`extraction.extract_requirements`, public data, hosted
      provider): role 25, keywords 30, that same CV overlap 10, plus a
      fourth term at 35 — share of the model's own `required_skills`
      the CV mentions, which isn't limited to the fixed vocabulary.
      `None` (the model was unavailable, or its answer didn't validate)
      falls straight back to the first formula."""
    text = f"{title}\n{description}".lower()
    reasons: list[str] = []
    passes = True

    if any(_contains(company.lower(), c) for c in profile.excluded_companies):
        passes = False
        reasons.append("excluded company")

    where = (location or "").lower()
    location_ok = (
        (remote and profile.remote_ok)
        or not profile.locations
        or any(_contains(where, loc) for loc in profile.locations)
    )
    if not location_ok:
        passes = False
        reasons.append(f"location {location or 'unknown'} not in your list")

    level = offer_level(title, description)
    if level is None and extracted is not None and extracted.seniority is not None:
        level = _LEVELS[extracted.seniority]
    if level is not None and level > _LEVELS[profile.seniority] + 1:
        passes = False
        reasons.append("seniority above your profile")

    role_hit = not profile.roles or any(
        _contains(title.lower(), r) for r in profile.roles
    )
    if not role_hit:
        reasons.append("title doesn't match your roles")

    matched = [k for k in profile.keywords if _contains(text, k)]
    missing = [k for k in profile.keywords if k not in matched]
    keyword_share = len(matched) / len(profile.keywords) if profile.keywords else 0.5

    cv_lower = cv_text.lower()
    cv_share = 0.0
    if cv_text:
        offer_terms = {
            w
            for w in _WORD.findall(description.lower())
            if len(w) > 2 and w in _SKILL_WORDS
        }
        if offer_terms:
            in_cv = {t for t in offer_terms if _contains(cv_lower, t)}
            cv_share = len(in_cv) / len(offer_terms)
            matched += sorted(t for t in in_cv if t not in [m.lower() for m in matched])

    required = extracted.required_skills if extracted else []
    extracted_share = 0.0
    if cv_text and required:
        in_cv = {s for s in required if _contains(cv_lower, s)}
        extracted_share = len(in_cv) / len(required)
        matched += sorted(
            s for s in in_cv if s.lower() not in [m.lower() for m in matched]
        )
        missing += [s for s in required if s not in in_cv and s not in missing]

    if required:
        score = round(
            25 * role_hit + 30 * keyword_share + 10 * cv_share + 35 * extracted_share
        )
    else:
        score = round(35 * role_hit + 40 * keyword_share + 25 * cv_share)
    return Match(passes, max(0, min(100, score)), matched, missing, reasons)


# Skill vocabulary for the CV overlap: deliberately a fixed list of tools
# and fields, so the comparison never depends on personal words in the CV.
_SKILL_WORDS = frozenset(
    """python r sql pandas numpy scikit-learn pytorch tensorflow spark scala java
    javascript typescript react docker kubernetes airflow postgresql mysql mongodb
    linux git aws gcp azure excel tableau nextflow snakemake bioinformatics genomics
    ngs statistics machine learning deep nlp fastapi django flask dbt etl
    power bi looker hadoop""".split()
)
