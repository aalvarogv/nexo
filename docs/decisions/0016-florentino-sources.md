# ADR 0016 — Florentino's sources: Greenhouse/Lever, Adzuna opt-in, GDELT for news

- **Status:** Accepted
- **Date:** 2026-12-23

## Context

Florentino (Block 9, `docs/agents/florentino.md`) needs two kinds of public data: job offers to score against the owner's profile, and recent news about a company he's applying to, for the prep pack and company brief. Both must be free, need no card, and must not scrape a site whose terms forbid it.

## Decision

**Offers: public job-board APIs, each one opt-in by configuration.**

- **Greenhouse** (`FLORENTINO_GREENHOUSE_BOARDS`) and **Lever** (`FLORENTINO_LEVER_COMPANIES`) are documented, keyless, public JSON endpoints (`boards-api.greenhouse.io`, `api.lever.co`) that companies choose to publish their own listings on. Either activates as soon as the owner sets a board token or company slug — no separate "enabled" flag, since an empty list is already off.
- **Adzuna** is opt-in and stays off until the owner sets `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`. Its free tier is described as being for evaluating the API, which is a looser guarantee than Greenhouse/Lever's "this is the public listings feed" — reviewing its current terms is on the owner, not assumed here.
- If none of the above is configured, `MockOfferSource` (a fixed synthetic mailbox of offers) is used, so tests and local development need no network or key.

**News: GDELT, enabled by default.** `FLORENTINO_NEWS_SOURCE=gdelt` is the default (`mock` is for tests and offline dev). GDELT's DOC 2.0 API needs no key and `gdeltproject.org/about.html` describes unrestricted commercial, academic and governmental use, conditioned on citing "the GDELT Project" and linking to gdeltproject.org for any use or redistribution. `CompanyBriefPublic.news_source` carries that choice to the frontend, which shows the attribution and link next to any point built from it — satisfying the condition without hard-coding "GDELT" into every news point itself. Results are cached in-process per company for a few hours, and a `429`/`5xx` gets two short backoff retries before the step fails; GDELT documents no rate limit, so this is politeness, not a workaround for one.

**Google News RSS: considered, dropped.** It was never implemented. Its terms are informal and its endpoint is not meant as an API (it exists for browser-side feed readers), which sits closer to the "scraping a site whose terms forbid it" line this project avoids elsewhere than GDELT's documented, citation-friendly terms do. Since GDELT already covers the "recent news about a company" need for free and with no key, there was no case left for taking on that risk.

## Consequences

- **Positive:** zero cost, no card, nothing scraped against a site's terms. A fresh clone works offline (mock sources) with no setup.
- **Positive:** GDELT's attribution requirement is met once, in the UI, rather than needing to be threaded through every stored `CompanyNewsItem`.
- **Negative:** Adzuna, Greenhouse and Lever each return offers in their own shape; `sources.py` normalises them into one `RawOffer`, so a fourth source means another adapter, not a rewrite.
- **Negative:** the in-process GDELT cache is lost on every restart (Render free tier sleeps and redeploys), so it only softens bursts within one run, not across the day. That's an acceptable trade for not standing up a dedicated cache table for a keyless, generously-limited source.
- **Follow-up:** if Adzuna's terms are reviewed and accepted, enabling it is only setting its two environment variables — no code change.
