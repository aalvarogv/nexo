"""Mourinho's best-practices knowledge base: short guidance summarised in
Mourinho's own words from LinkedIn's published advice, each with its
source. Static data, reviewed by hand — never scraped.

Checked 2026-12-23. Where a source is third-party reporting of LinkedIn's
advice, it says so.
"""

from typing import TypedDict


class Tip(TypedDict):
    key: str
    tip: str
    source: str
    source_url: str


TIPS: tuple[Tip, ...] = (
    {
        "key": "audience",
        "tip": "Write for the audience you want to reach — say who the post is for and what they get from it.",
        "source": "LinkedIn Creators FAQ",
        "source_url": "https://members.linkedin.com/linkedin-creators-faq",
    },
    {
        "key": "conversation",
        "tip": "Aim for real professional conversation: end with a genuine question, not a request for likes.",
        "source": "LinkedIn Creators FAQ",
        "source_url": "https://members.linkedin.com/linkedin-creators-faq",
    },
    {
        "key": "cadence",
        "tip": "Post on a steady cadence; a few posts a week you can keep up beats bursts.",
        "source": "LinkedIn Creators FAQ",
        "source_url": "https://members.linkedin.com/linkedin-creators-faq",
    },
    {
        "key": "hashtags",
        "tip": "Use a few relevant hashtags, and tag people only when the post is really about them.",
        "source": "LinkedIn Creators FAQ",
        "source_url": "https://members.linkedin.com/linkedin-creators-faq",
    },
    {
        "key": "original",
        "tip": "Share your own experience; don't copy other people's posts — reshare with your own take instead.",
        "source": "LinkedIn blog: content recommendations to avoid",
        "source_url": "https://www.linkedin.com/blog/content-recommendations-avoid",
    },
    {
        "key": "no_bait",
        "tip": 'Avoid engagement bait ("comment YES", "like if you agree"): it is treated as spam.',
        "source": "Social Media Today, reporting LinkedIn's posting dos and don'ts (third-party)",
        "source_url": "https://www.socialmediatoday.com/news/linkedin-shares-notes-posting-dos-donts/",
    },
    {
        "key": "short_authentic",
        "tip": "Keep it relevant, short and authentic.",
        "source": "LinkedIn Help: best practices for sponsored content (Page posts)",
        "source_url": "https://www.linkedin.com/help/lms/answer/39571",
    },
    {
        "key": "plan",
        "tip": "Plan topics ahead so posting doesn't depend on inspiration on the day.",
        "source": "LinkedIn for Nonprofits: how to plan content",
        "source_url": "https://nonprofit.linkedin.com/resource-hub/posting/how-to-plan-content",
    },
)
