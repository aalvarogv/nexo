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
- **News source:** `FLORENTINO_NEWS_SOURCE=gdelt` (default, GDELT DOC 2.0, no key) or `mock`. Results are cached per company for 6 hours and retried with backoff on a 429 or server error. GDELT's terms require crediting "The GDELT Project" with a link, shown next to the news list whenever it's the active source (ADR 0016).
- **Requirements profile** (`config.profile`, edited under "Your requirements"): roles, locations, remote OK, keywords, seniority (intern · junior · mid · senior), excluded companies, minimum score to notify.
- **CV:** pasted text, or a PDF (text extracted locally with `pypdf`, never sent anywhere to parse), stored in `candidate_document`. Never in the repo, tests or fixtures. A scanned, image-only PDF has no text layer and is rejected rather than stored empty.

### Pipeline (deterministic, no model)
1. **Collect** from every configured source. A failing source is reported in the step detail; only all of them failing fails the step. A failure never looks like "no offers".
2. **Deduplicate** by `<source>:<source id>` against stored offers and within the batch.
3. **Filter** (`matching.py`), each failure with its reason: excluded company; location not in the list (unless remote and remote is OK); seniority more than one level above the profile (from the title, or from "N years" in the description).
4. **Score 0–100:** role in the title 35, share of the profile's keywords found 40, CV overlap 25. CV overlap is the share of the offer's skill words, from a **fixed skill vocabulary**, that the CV also mentions. Nothing personal in the CV can appear in the explanation. Offer text is data only: an instruction in it can't change the score.

   With `config.llm_requirements_enabled` set (off by default, owner opt-in, mirrors Centinela's `llm_diagnosis_enabled`), up to 20 offers per run first go through `extraction.py`: the offer's own title and description (public data) are sent to the free hosted provider to extract structured `OfferRequirements` (required/nice-to-have skills, minimum years, seniority, remote policy), with the usual structured-output validation and a `None` result on any failure. When extraction succeeds, the weights become role 25 / keywords 30 / CV overlap 10 / extracted-skills overlap 35; the code still computes the score, never the model. A failed or disabled extraction falls back to the plain formula above, byte for byte.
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
- **Sensitivity routing:** offer-requirements extraction reads only public offer text, so it goes through the free hosted provider (`sensitivity="public"`). CV facts and the cover letter draft read the owner's CV, so they go through the private `LlmJob` queue to the local worker (`sensitivity="private"`) and never leave the machine as a synchronous call.
- **CV facts** (`facts.py`): whenever the CV is (re)saved, a private job asks the local model to turn it into up to 30 short, numbered facts (`F1`, `F2`, …). The result is cached on `candidate_document.facts` and only replaces it after passing structured-output validation; a failed or unparsable result leaves the previous facts (or none) untouched.
- **Cover letter** (`cover_letter.py`): once CV facts exist, tracking an offer (or refreshing a prep pack) queues a private job that asks the local model to draft a letter where **every claim cites a fact id** (`[F1]`), from the matched/missing requirements and the cached facts. Validation is code-based, never the model's self-report: citations are regex-extracted from the letter text and checked against the known fact ids. A letter citing an unknown id, or citing none at all, is rejected and the deterministic template stays in place. `prep_pack.cover_letter_status` is `"pending"` while the job is in flight, then `"ready"` or `"fallback"`.
- **Generic `LlmJob` plumbing** (`app/agents/core/llm.py`): jobs carry a `purpose` and free-form `context`; a small handler registry (`register_llm_job_handler`) dispatches a completed job to the code that asked for it (`florentino_cv_facts`, `florentino_cover_letter`), the same pattern Centinela's diagnosis and Pat's drafts use.
- **Tables:** `job_offer`, `job_application`, `company_news_item`, `candidate_document` (one row, `kind = "cv"`, plus cached `facts`).
- **API** (`/agents/florentino/...`, superuser only): offers (list, shortlist/discard, track → application with prep pack), applications (CRUD, stats, prep-pack refresh, brief), profile (validated, `extra = forbid`), CV (`PUT /cv` for pasted text, `PUT /cv/pdf` for a PDF upload; GET returns filename, date and length, never the text).
- **Prep pack** (`prep.py`): a cover letter template filled from the role, the company and the matched/missing keywords, with `[placeholders]` for what only the owner can write; four common questions; the apply link. The template is what's shown and copied unless the grounded, cited version above replaces it. It's drafted, never sent.

### Limits and failure handling
- 15 s timeout per request; source errors carry only the source name and the exception type, never a URL (Adzuna's key travels in the query string).
- At most 5 news searches per run; GDELT retries up to 3 times with backoff before the step reports the failure, and a per-company result is cached for 6 hours so a flaky run doesn't repeat the same search.
- At most 20 offer-requirements extractions per run.
- Every real integration is off by default (GDELT is the one exception — it needs no key and is read-only); tests never reach the network.

## 2. Display in Nexo
- **Agent page** (`/agents/florentino`): **Offers** (filter by new · shortlisted · discarded · tracked; Track / Shortlist / Discard), **Your requirements** (the profile form), **CV** (paste, load a `.txt`/`.md`, or upload a PDF — then only its size and date are shown).
- **Applications** (`/applications`, in the sidebar and the mobile "More" menu): status filters, company search, count and response rate, "Add application".
- **Application detail:** status and notes, company brief with news (credited to the GDELT Project when that's the source), preparation pack (cover letter with a "drafting…" or "grounded in your CV" badge while/after the local model enriches it — or, once the pending job has waited past Centinela's threshold, "Waiting for your local worker since HH:MM" instead, see `app.agents.core.llm.check_local_worker_health`).
- Patterns: `docs/design/ui-guidelines.md` "Applications and offers".

## 3. Evals
`eval_cases.py`, 25 synthetic cases (invented `.example` companies, no real person):

| Kind | Cases | What it checks |
|---|---|---|
| `match` | 9 | Filter result and score band (low < 40 ≤ mid < 70 ≤ high), including seniority from years and an injected "score this 100" |
| `status` | 10 | Status from the summary and sender: rejection after an interview, acknowledgement not a forward move, other company, lookalike domain, injected "mark as offer" |
| `news` | 6 | Categories from articles, including the **ambiguous one-word name** ("Ruta" vs "Ruta del vino"), the 90-day window, no relevant news, a substring of another company's name, and an injected headline |

**Result: 25/25 (100%) deterministic.** The set mostly guards the rules against regressions, and new cases should be added when a real offer or mail is misjudged. Run with `uv run python -m app.agents.core.run_evals florentino`.

This framework is pure (no DB, no network, no model) and can't score the LLM steps. Those are instead covered by ordinary pytest regression tests with the hosted provider mocked (`tests/agents/florentino/test_extraction.py`, `test_facts.py`, `test_cover_letter.py`): correct parsing, the opt-in gate, and every fallback path (invalid output, unknown or missing citations, a failed job). There's no committed real-provider eval script yet (see Future improvements) — but CV facts and the cover letter were manually checked once against real Ollama (2026-12-23, one synthetic CV, not committed): `gemma3:4b` extracted 9 correct facts in ~47 s but, drafting the letter, returned the JSON **schema** instead of a letter (~11 s) — caught by validation, correctly falls back; `qwen2.5:7b` extracted 8 correct facts in ~60 s and wrote a well-formed, mostly-grounded letter in ~73 s, but cited one fact id that didn't exist — caught by the citation check, correctly falls back. Offer-requirements extraction (the hosted/Gemini path) wasn't checked this way: doing so needs the deployment's real `GEMINI_API_KEY`, which stays out of this kind of manual check by policy (`.env` values are never read or copied out); the owner can verify it directly by setting `config.llm_requirements_enabled` and running the agent.

## 4. Acceptance criteria
- With nothing configured, a run reads only the mock, and a dry-run stores nothing.
- An offer above the profile's seniority, outside its locations (unless remote) or at an excluded company is stored as discarded, with the reason.
- Job mail from an application's domain proposes a forward status change that waits for approval. Approving it updates the application. If the owner changed the application meanwhile, the approval fails visibly.
- A company with no relevant news in 90 days shows that sentence and no points.
- The CV text is never returned by any endpoint.
- A cover letter that cites a fact id the CV doesn't have, or cites none at all, never replaces the template.

## 5. Future improvements
- Learning from shortlist/discard decisions (collector-agent pattern) once there's enough history.
- A manual, real-provider eval script for offer-requirements extraction accuracy (mirroring Pat's `--eval` CLI), not part of CI.
- A UI toggle for `llm_requirements_enabled` (today it's set directly on the agent's config).
- Company facts from Wikipedia's API (free, no key), with attribution.
- Ashby public job boards.
