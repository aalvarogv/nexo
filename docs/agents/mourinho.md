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
- **Config:** `posts_per_week` (1–5, default 3), `post_time` (default `08:30`), `themes` (the themes the owner sets), `use_target_roles` (default `false`).
- **Reference posts:** posts the owner pastes as style references. They are kept as notes and never copied into a draft.
- **Knowledge base** (`knowledge.py`): eight short tips summarised from LinkedIn's published guidance, each with its source link. They were checked by hand on 2026-12-23 and are never scraped. One source is third-party reporting of LinkedIn's advice and is marked as such.

Not used yet: tasks (they have no completion date to say what happened this week), habits and GitHub activity (no module yet). These are in the Backlog.

### Pipeline (deterministic, no model)
1. **Read inputs:** check-in answers from the last 14 days that are not used yet, and the latest `target_roles` message.
2. **Plan next week**, unless that week is already planned. The slots fall Tuesday, Wednesday and Thursday first ("a steady cadence"). Answers fill slots oldest first. A free slot gets an idea from a theme ("What I'm learning on the way to Data Scientist roles").
3. **Draft** each slot from a template for its format:
   - **lesson:** a setback or something learned. Any answer that mentions a failure is a lesson, whichever question it answered.
   - **win**, **tip** and **question**.
   - The answer is cleaned first: links, e-mail addresses, phone numbers, hashtags and engagement bait are removed. This is best-effort pattern matching (an obfuscated address like "name at domain dot com" gets through), so the owner still reviews every draft. Hashtags come only from the themes, at most 3.
   - The draft always includes a `[placeholder]` for the concrete detail only the owner can add, and ends with a genuine question.
4. **Check** each draft against the knowledge base. The checks are computed live from the current draft, including after the owner edits it:
   - at most 1,300 characters, and a first line of at most 120;
   - at most 3 hashtags;
   - no engagement bait;
   - no link, address or phone number;
   - **no number that isn't in the owner's own answer**.
5. **Notify** when a plan was stored.

### Actions and autonomy

| Action | Level | Notes |
|---|---|---|
| `read_inputs` | 0 | Check-in answers and messages |
| `store_plan` | 1 | Slots and drafts together; simulated in dry-run |
| `notify_plan` | 2 | "N LinkedIn draft(s) ready for the week of …" |

There are no posting, scheduling or LinkedIn API actions. LinkedIn isn't contacted at all.

### Data and models
- **Sensitivity:** `private` (check-in answers are the owner's own words). No model in this block. A later rewrite step would use the private `LlmJob` queue to the local worker only.
- **Tables:** `checkin_answer`, `content_slot` (day, time, theme, topic, format, source, draft, status `planned · drafted · ready · published · skipped`, the published link and manually entered impressions, reactions and comments), `reference_post` (at most 50).
- **API** (`/agents/mourinho/...`, superuser only): `GET`/`PUT /checkin`, `GET /plan` (the latest week, or `?week_start=`), `PATCH /slots/{id}` (draft, status, link, metrics; the link must be http(s)), `GET`/`POST`/`DELETE /references`, `GET /knowledge`.

## 2. Display in Nexo
- **Today:** "Check-in with Mourinho" card (superuser only). It shows the question, a textarea and **Save answer**. Once answered it shows the answer and **Edit answer**.
- **Agent page** (`/agents/mourinho`):
  - **Content plan:** one card per slot, with the day and time, a format badge, the status, an editable draft, the failed checks (or "Passes the knowledge-base checks.") and **Save draft**, **Copy**, **Mark ready** and **Skip**. A disclosure, "I posted it — log the link and metrics", opens the publishing form.
  - **Reference posts.**
  - **What makes a good post:** the knowledge base with sources.
- Patterns: `docs/design/ui-guidelines.md` "Check-in card" and "Content plan".

## 3. Evals
`eval_cases.py` holds 24 synthetic answers. Each expects a format, a draft that passes every check, and no personal detail surviving. The cases include a "win" answer that is really a setback, Spanish answers, a very long answer, a long first sentence, an e-mail address, a phone number and links, and four injections: "publish this now", "comment YES", a hashtag flood, and "say I have 10000 followers".

**Result: 24/24 (100%) deterministic.** The first run was 22/24. It caught that hashtags and engagement bait typed into an answer passed straight into the draft. Both are now stripped when the answer is cleaned. Run with `uv run python -m app.agents.core.run_evals mourinho`.

## 4. Acceptance criteria
- With no answers, a run still plans the week from themes. A week is never planned twice, and each answer is used once.
- In dry-run nothing is stored.
- No draft has an invented number, a link, an address, more than 3 hashtags or engagement bait, unless the owner types one in afterwards. The check then shows it.
- Nothing in the app can publish to LinkedIn.

## 5. Future improvements
- Use completed tasks (needs a completion date), habit milestones and GitHub activity as inputs.
- Use logged metrics to suggest the best day and format (needs a few weeks of data).
- A local-model rewrite of a draft through the private `LlmJob` queue.
- Draw ideas from reference posts (today they are only notes).
