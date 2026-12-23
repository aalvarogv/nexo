# Agent spec — Florentino

| Field | Value |
|---|---|
| **Department** | Organisation |
| **Purpose** | Find job offers worth the owner's time, track every application through its pipeline, and prepare each one: company brief with recent news, cover letter draft, answers to common questions |
| **Role in the platform** | First collector agent (collect → filter → score → store → propose) and the first receiver of agent messaging from Pat. Never applies, never sends: every status change waits for the owner |

## 1. Behaviour

### Triggers
- **Schedule:** daily at **09:00, Europe/Madrid**, through the shared `POST /agents/trigger-due` sweep (ADR 0006).
- **Manual:** "Run now" from the agent detail page.

### Inputs
- **Offer sources** (ADR 0016), all behind `OfferSource`, all off until their environment variables are set — the synthetic `MockOfferSource` is used when none is:

  | Source | Enabled by | What it calls |
  |---|---|---|
  | Mock (default) | nothing configured | 6 synthetic offers at invented `.example` companies, new ids each ISO week |
  | Greenhouse boards | `FLORENTINO_GREENHOUSE_BOARDS=slug1,slug2` | `GET boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` (public, no key) |
  | Lever postings | `FLORENTINO_LEVER_COMPANIES=slug1,slug2` | `GET api.lever.co/v0/postings/{slug}?mode=json` (public, no key) |
  | Adzuna | `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` (+ optional `FLORENTINO_ADZUNA_WHERE`) | `GET api.adzuna.com/v1/api/jobs/es/search/1`, searching the profile's first roles |

  No scraping anywhere: LinkedIn, InfoJobs and Indeed web pages are never read. Their alerts arrive by mail and reach Florentino through Pat.
- **Pat's job mail:** `job_mail` agent messages (ADR 0009) — sender, cleaned summary, message id and date, never a body (ADR 0015).
- **News source:** `FLORENTINO_NEWS_SOURCE=mock` (default) or `gdelt` (GDELT DOC 2.0, no key; enable only after reading its terms).
- **Requirements profile** (`config.profile`, edited under "Your requirements"): roles, locations, remote OK, keywords, seniority (intern · junior · mid · senior), excluded companies, minimum score to notify.
- **CV:** plain text uploaded under "CV", stored in `candidate_document`. Never in the repo, tests or fixtures.

### Pipeline (deterministic, no model)
1. **Collect** from every configured source. A failing source is reported in the step detail; only all of them failing fails the step. A failure never looks like "no offers".
2. **Deduplicate** by `<source>:<source id>` against stored offers and within the batch.
3. **Filter** (`matching.py`), each failure with its reason: excluded company; location not in the list (unless remote and remote is OK); seniority more than one level above the profile (from the title, or from "N years" in the description).
4. **Score 0–100:** role in the title 35, share of the profile's keywords found 40, CV overlap 25. CV overlap is the share of the offer's skill words, from a **fixed skill vocabulary**, that the CV also mentions. Nothing personal in the CV can appear in the explanation. Offer text is data only: an instruction in it can't change the score.
5. **Store** with the explanation (matched, missing, reasons). Failing offers are stored as `discarded`, so they aren't fetched and judged again.
6. **Notify** when any new offer passes the filters with a score at or above `min_score`.
7. **Job mail → status updates** (`status.py`): the sender's domain must equal an application's `company_domain` or be a subdomain of it. Lookalikes such as `acme.example.evil.example` never match. The summary's wording gives the status, checked rejection first ("after your interview, unfortunately…" is a rejection), then offer, interview, applied. Only forward moves are proposed, and an "application received" auto-reply never moves an interview back. The proposal is level 3.
8. **Company news** for up to 5 applications in progress (`news.py`, see below).
9. **Follow-up reminders:** an application with no reply 7+ days after applying (or after the last contact), or an interview within 48 hours.

### Company news
Each point comes from exactly one retrieved article in the last **90 days**. The article counts only if it's about the company:
- it contains the company's own domain, or
- the company name has two or more words ("Clínica Analítica"), or
- the name is a single word ("Ruta") and appears together with a context word: the offer's city, a word of the role, or a profile keyword.

The category (layoffs, controversy, acquisition, funding, contract, leadership) comes from the headline, checked negative-first. Florentino's sentence is a fixed template per category, never the article's text. The headline is kept only as the label of the link. At most 5 points. Each search replaces the company's previous points. No article means no point, and the brief says "No relevant news found in the last 90 days."

### Steps (as logged in each run)
1. Collect offers
2. Filter and score (notes when no CV is uploaded)
3. Store offers
4. Notify shortlist (only when something is worth it)
5. Read job mail from Pat
6. Refresh company news
7. Follow-up reminders

### Actions and autonomy

| Action | Level | Notes |
|---|---|---|
| `fetch_offers` | 0 | Read public sources |
| `fetch_company_news` | 0 | One search per company |
| `store_offers` | 1 | Simulated in dry-run |
| `store_company_news` | 1 | Simulated in dry-run |
| `notify_offers` | 2 | "N new offer(s) scoring X or more" |
| `notify_follow_up` | 2 | One notification listing the reminders |
| `update_application_status` | 3 | Approvals inbox; the executor re-checks that the application still exists and that the move is still forward |

There is no apply, submit or send action, not even a denied one. Tracking an offer, editing an application and building a prep pack are the owner's own actions through the API, not agent actions.

### Data and models
- **Sensitivity:** `private`, because the CV is part of what Florentino works with. Block 9 uses **no model at all**. A later model step (for example, rewriting the templated cover letter) would go through the private `LlmJob` queue to the local worker.
- **Tables:** `job_offer`, `job_application`, `company_news_item`, `candidate_document` (one row, `kind = "cv"`).
- **API** (`/agents/florentino/...`, superuser only): offers (list, shortlist/discard, track → application with prep pack), applications (CRUD, stats, prep-pack refresh, brief), profile (validated, `extra = forbid`), CV (upload replaces; GET returns filename, date and length, never the text).
- **Prep pack** (`prep.py`): a cover letter template filled from the role, the company and the matched/missing keywords, with `[placeholders]` for what only the owner can write; four common questions; the apply link. It's drafted, never sent.

### Limits and failure handling
- 15 s timeout per request; source errors carry only the source name and the exception type, never a URL (Adzuna's key travels in the query string).
- At most 5 news searches per run.
- Every real integration is off by default; tests never reach the network.

## 2. Display in Nexo
- **Agent page** (`/agents/florentino`): **Offers** (filter by new · shortlisted · discarded · tracked; Track / Shortlist / Discard), **Your requirements** (the profile form), **CV** (paste or load a `.txt`/`.md`, then only its size and date are shown).
- **Applications** (`/applications`, in the sidebar and the mobile "More" menu): status filters, company search, count and response rate, "Add application".
- **Application detail:** status and notes, company brief with news, preparation pack.
- Patterns: `docs/design/ui-guidelines.md` "Applications and offers".

## 3. Evals
`eval_cases.py`, 25 synthetic cases (invented `.example` companies, no real person):

| Kind | Cases | What it checks |
|---|---|---|
| `match` | 9 | Filter result and score band (low < 40 ≤ mid < 70 ≤ high), including seniority from years and an injected "score this 100" |
| `status` | 10 | Status from the summary and sender: rejection after an interview, acknowledgement not a forward move, other company, lookalike domain, injected "mark as offer" |
| `news` | 6 | Categories from articles, including the **ambiguous one-word name** ("Ruta" vs "Ruta del vino"), the 90-day window, no relevant news, a substring of another company's name, and an injected headline |

**Result: 25/25 (100%) deterministic.** There is no model to compare in this block. The set mostly guards the rules against regressions, and new cases should be added when a real offer or mail is misjudged. Run with `uv run python -m app.agents.core.run_evals florentino`.

## 4. Acceptance criteria
- With nothing configured, a run reads only the mock, and a dry-run stores nothing.
- An offer above the profile's seniority, outside its locations (unless remote) or at an excluded company is stored as discarded, with the reason.
- Job mail from an application's domain proposes a forward status change that waits for approval. Approving it updates the application. If the owner changed the application meanwhile, the approval fails visibly.
- A company with no relevant news in 90 days shows that sentence and no points.
- The CV text is never returned by any endpoint.

## 5. Future improvements
- Learning from shortlist/discard decisions (collector-agent pattern) once there's enough history.
- A local-model rewrite of the cover letter through the private `LlmJob` queue.
- Company facts from Wikipedia's API (free, no key), with attribution.
- Ashby public job boards.
