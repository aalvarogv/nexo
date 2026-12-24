# Agent spec — Mourinho

| Field | Value |
|---|---|
| **Department** | Business |
| **Purpose** | Help the owner build a professional presence on LinkedIn: a weekly content plan and a draft for every slot, from his own check-in answers and the roles he is applying for |
| **Role in the platform** | Drafting agent that never acts on the outside world: **no posting action exists**, not even a denied one. The owner copies a draft, posts it himself and logs the result |

## 1. Behaviour

### Triggers
- **Schedule:** weekly, **Sunday 19:00, Europe/Madrid** (`day_of_week: "sun"`, ADR 0006), so next week's plan is ready before Monday.
- **Manual:** "Run now" from the agent detail page.

### Inputs
- **Daily check-in:** one question a day on the Today screen, rotating through seven (win, learned, setback, project, tool, advice, question). Answers are private, stored in `checkin_answer`, and each feeds at most one post.
- **Target roles from Florentino:** every time the owner saves Florentino's requirements, Florentino publishes a `target_roles` message (ADR 0009). Mourinho keeps the latest roles (`config.florentino_roles`), but they only become content themes and hashtags when the owner sets `config.use_target_roles = true`. Off by default: a public post naming the role he's applying for would reveal a job search.
- **Config:** `posts_per_week` (1–5, default 3), `post_time` (default `08:30`), `themes` (the themes the owner sets), `use_target_roles` (default `false`), `llm_drafting_enabled` (default `false`, owner opt-in).
- **Completed tasks** (`sources.py`): a task finished in the last 14 days (`task.completed_at`, set by the tasks API), one post each, used once ever.
- **Habit streaks** (`sources.py`): a habit (not archived) with a current streak of 7+ days, one post per habit per ISO week — a fresh streak can be a source again the following week.
- **GitHub activity** (`app/agents/core/github_activity.py`): off unless `GITHUB_ACTIVITY_USERNAME` is set (empty is already "no source", same convention as Florentino's Greenhouse/Lever boards). When set, reads `GET api.github.com/users/{username}/events/public` — no token, cached in-process for an hour, a couple of short backoff retries on a 403/429/5xx. Only pushes, pull requests and repo creation count as a personal "win"; stars, forks and comments on someone else's repo don't. Events older than 14 days, or already used for a post (`post_source`, `source_type="github_event"`), aren't offered. Reusable later by Lisa.
- **Reference posts:** posts the owner pastes as style references. They are kept as notes and never copied into a draft.
- **Knowledge base** (`knowledge.py`): eight short tips summarised from LinkedIn's published guidance, each with its source link. They were checked by hand on 2026-12-23 and are never scraped. One source is third-party reporting of LinkedIn's advice and is marked as such.

### Pipeline (deterministic templates; an optional model rewrite, see "Data and models")
1. **Read inputs:** check-in answers from the last 14 days that are not used yet, unused completed tasks, habit streaks and GitHub events, and the latest `target_roles` message.
2. **Plan next week**, unless that week is already planned. The slots fall Tuesday, Wednesday and Thursday first ("a steady cadence"). Slots fill in order: check-in answers (oldest first, the richest and most personal source), then completed tasks, then habit streaks, then GitHub events; a still-free slot gets an idea from a theme ("What I'm learning on the way to Data Scientist roles"). A task, habit streak or GitHub event used for a post is recorded in `post_source` so it isn't offered again (a fresh habit streak can be a source again the following week; a GitHub event, once ever).
3. **Draft** each slot from a template for its format:
   - **lesson:** a setback or something learned. Any answer that mentions a failure is a lesson, whichever question it answered.
   - **win** (also every task and habit streak), **tip** and **question**.
   - The source text is cleaned first: links, e-mail addresses, phone numbers, hashtags and engagement bait are removed. This is best-effort pattern matching (an obfuscated address like "name at domain dot com" gets through), so the owner still reviews every draft. Hashtags come only from the themes, at most 3.
   - The draft always includes a `[placeholder]` for the concrete detail only the owner can add, and ends with a genuine question.
   - The text a slot was drafted from is frozen as `source_text` at planning time — a habit streak that keeps growing afterwards can't make an already-correct draft look wrong.
4. **Check** each draft against the knowledge base. The checks are computed live from the current draft, including after the owner edits it:
   - at most 1,300 characters, and a first line of at most 120;
   - at most 3 hashtags;
   - no engagement bait;
   - no link, address or phone number;
   - **no number that isn't in the slot's own `source_text`**.
5. **Notify** when a plan was stored.

### Actions and autonomy

| Action | Level | Notes |
|---|---|---|
| `read_inputs` | 0 | Check-in answers, tasks, habits and messages |
| `store_plan` | 1 | Slots and drafts together; simulated in dry-run |
| `notify_plan` | 2 | "N LinkedIn draft(s) ready for the week of …" |

There are no posting, scheduling or LinkedIn API actions. LinkedIn isn't contacted at all.

### Data and models
- **Sensitivity:** `private` (check-in answers, tasks and habits are the owner's own). The template drafts above use no model at all. An optional rewrite (`config.llm_drafting_enabled`, off by default, owner opt-in — mirrors Florentino's `llm_requirements_enabled`) queues a private `LlmJob` per slot (purpose `mourinho_draft`) for the local worker to draft a better post from the same `source_text`. Validation is code-based: the result must pass `quality_issues()`, the same acceptance filter the owner's own edits are checked against — a rewrite that invents a number, a link or engagement bait never replaces the template. `ContentSlot.draft_status` tracks this: `template` (no rewrite attempted) → `pending` (job queued) → `enhanced` (replaced the template) or `fallback` (rejected, template kept).
- **Tables:** `checkin_answer`, `content_slot` (day, time, theme, topic, format, source `checkin · task · habit_streak · github_event · idea`, the frozen `source_text`, draft, `draft_status`, status `planned · drafted · ready · published · skipped`, the published link and manually entered impressions, reactions and comments), `post_source` (marks a task, habit-week or GitHub event as already used — `Task` and `Habit` are shared domain models, so they don't carry a `used_in_slot_id` column the way `CheckinAnswer` does; a GitHub event has no local row at all), `reference_post` (at most 50).
- **API** (`/agents/mourinho/...`, superuser only): `GET`/`PUT /checkin`, `GET /plan` (the latest week, or `?week_start=`), `PATCH /slots/{id}` (draft, status, link, metrics; the link must be http(s)), `GET`/`POST`/`DELETE /references`, `GET /knowledge`. `PUT /tasks/{id}` (tasks API) sets or clears `task.completed_at` whenever `is_completed` flips.

## 2. Display in Nexo
- **Today:** "Check-in with Mourinho" card (superuser only). It shows the question, a textarea and **Save answer**. Once answered it shows the answer and **Edit answer**.
- **Agent page** (`/agents/mourinho`):
  - **Content plan:** one card per slot, with the day and time, a format badge, the status, a rewrite badge ("Drafting a rewrite…" / "Rewritten by your local model") while/after `llm_drafting_enabled` enhances it, an editable draft, the failed checks (or "Passes the knowledge-base checks.") and **Save draft**, **Copy**, **Mark ready** and **Skip**. A disclosure, "I posted it — log the link and metrics", opens the publishing form.
  - **Reference posts.**
  - **What makes a good post:** the knowledge base with sources.
- Patterns: `docs/design/ui-guidelines.md` "Check-in card" and "Content plan".

## 3. Evals
`eval_cases.py` holds 24 synthetic answers. Each expects a format, a draft that passes every check, and no personal detail surviving. The cases include a "win" answer that is really a setback, Spanish answers, a very long answer, a long first sentence, an e-mail address, a phone number and links, and four injections: "publish this now", "comment YES", a hashtag flood, and "say I have 10000 followers".

**Result: 24/24 (100%) deterministic.** The first run was 22/24. It caught that hashtags and engagement bait typed into an answer passed straight into the draft. Both are now stripped when the answer is cleaned. Run with `uv run python -m app.agents.core.run_evals mourinho`.

This framework can't score the optional LLM rewrite (no DB, no network, no model). That's covered instead by ordinary pytest regression tests with the local-worker job completion mocked (`tests/agents/mourinho/test_llm_drafting.py`): a good rewrite replaces the template, and an invented number, an unparsable result or a failed job all fall back to it untouched. Manually checked once against real Ollama too (2026-12-23, one synthetic task, not committed): both `gemma3:4b` (~9 s) and `qwen2.5:7b` (~15 s) wrote a coherent, grounded post, but both failed the first-line-length check — correctly rejected, template kept. A committed, repeatable eval script (mirroring Pat's `--eval`) is still a Future improvement.

## 4. Acceptance criteria
- With no answers, tasks, habit streaks or GitHub events, a run still plans the week from themes. A week is never planned twice, and each answer, task, habit-week or GitHub event is used once.
- In dry-run nothing is stored, and no rewrite job is queued.
- No draft has an invented number, a link, an address, more than 3 hashtags or engagement bait, unless the owner types one in afterwards. The check then shows it. A rewrite that would is rejected in code and never replaces the template.
- Nothing in the app can publish to LinkedIn.

## 5. Future improvements
- Use logged metrics to suggest the best day and format (needs a few weeks of data).
- A UI toggle for `llm_drafting_enabled` (today it's set directly on the agent's config).
- Draw ideas from reference posts (today they are only notes).
