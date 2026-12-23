# UI Guidelines

This document defines how Nexo looks and behaves. Every screen and component should follow it. When a new pattern is needed, add it here first.

## 1. Principles

1. **Every number has context.** Never show a bare value. Pair it with a target, a comparison or a trend: "5 of 8 tasks done · yesterday 6", not "5".
2. **Proactive, not passive.** Nexo should surface what matters today without being asked: an event in two hours, a task overdue, a trip tomorrow.
3. **Mobile first.** Primary use is an iPhone (installed as a PWA). Design for a 390 px wide screen, then scale up to tablet and desktop.
4. **Glanceable.** The "Today" screen must answer "what do I need to know right now?" in under five seconds.
5. **Calm.** Few colours used with intent, generous spacing, subtle motion. No visual noise.

## 2. Visual system

### Theme
- Dark theme by default; light theme supported. Theme follows the system setting and can be toggled.
- Implement colours as design tokens (CSS variables via the shadcn/ui theme), never as hard-coded values in components.

### Colour by domain
Each life area has one accent colour, used consistently for its cards, icons and charts:

| Domain | Accent (suggested) |
|---|---|
| Agenda | Blue |
| Tasks | Amber |
| Mail | Violet |
| Weather | Neutral / slate |
| Habits | Green |
| Money (later) | Teal |
| Plans & goals (later) | Rose |

Accents are muted and warm on dark backgrounds; avoid saturated neon colours. Status colours (success, warning, danger) are separate from domain accents.

### Department colours

Agent **departments** (see `docs/agents/architecture.md`) are a different concept from colour domains above — a department groups agents by life area, a domain colours a UI element. Departments reuse domain colours so an agent's output matches the screen it feeds:

| Department | Reuses domain | Colour |
|---|---|---|
| Communication | Mail | Violet |
| Agenda | Agenda | Blue |
| Organisation | Tasks | Amber |
| Environment | Weather | Slate |
| Health | Habits | Green |
| Finance | Money | Teal |
| Business | — | Orange (new token) |
| System | — | Neutral grey (doesn't compete with the other accents) |

New departments need an entry in this table before they are used in the interface.

**Intensity by theme:** in dark theme, a `MetricCard` carries its domain colour as the card's own background — a muted solid fill with light text on top, no neutral card around it. In light theme the card stays neutral/white, and the domain colour shows as a left accent bar plus a tinted icon and value — restrained, not filled. The card itself is the colour block; don't nest it inside another neutral card.

### Shape and spacing
- Cards with large rounded corners (`rounded-2xl`), soft borders or subtle elevation, no heavy shadows.
- Consistent spacing scale (Tailwind defaults). Cards breathe: ample internal padding.

### Typography hierarchy
- **Metric value:** large and bold — the first thing the eye sees.
- **Label:** small, uppercase or medium weight, above the value.
- **Context line:** small, muted, below the value (comparison, target, date).
- Greeting and section titles are the only other large text on screen.

## 3. Core components

### MetricCard
Label, value and a context line. Optional: progress towards a target, trend arrow, domain accent. See "Intensity by theme" above for how the domain accent behaves per theme.
> Example: `TASKS TODAY` · **5 / 8** · "Yesterday 6 · 2 overdue"

### ContextCard
A highlighted card that appears only when relevant, generated from data (calendar, tasks, weather). Contains a title, a short explanation and an optional checklist.
> Example: "Exam on Friday · 2 days left" with a preparation checklist.

### TaskList
Compact rows with checkbox, title, due-date chip (Today, Overdue, date) and domain tag. The domain tag only shows in lists that mix domains (e.g. "Today" when it combines tasks, events and mail); a single-domain list omits it. Inline "Add task" at the end. Completing a task gives immediate visual feedback.

### WeatherCard
Current temperature and condition, today's high/low and rain probability, compact three-day forecast.

### Day tabs
A segmented control switching between **Today · Tomorrow · Day after** inside a detail view (e.g. the Weather view). Built on the existing `Tabs` component; the active tab uses the screen's domain accent, inactive tabs stay neutral.

### Hourly chart
A combined line + bar chart for one day's hourly detail: a solid line in the screen's domain accent for the primary metric (e.g. temperature), a lighter or dashed line in the same accent for a secondary metric (e.g. feels-like), and a bar series in a neutral muted colour for a different unit (e.g. rain probability) on its own axis — never a second saturated accent, per "few colours used with intent" (§1). Shows a skeleton with the same layout while loading (see "Skeleton states").

### HabitList
Compact rows, one per habit: name, a check-in control (checkbox for a boolean habit; a number input plus its unit for a numeric one, e.g. "7,200 / 8,000 steps"), and a 7-day strip (seven small dots/squares, oldest to newest, filled for a done day). A habit auto-filled by an agent (Baymax) shows a small sync icon next to its check-in control instead of hiding the control — the owner can still override a given day. Current and best streak (e.g. "🔥 5 · best 12") show under the name, omitted entirely for a habit with no streak yet rather than showing "0". Inline "Add habit" at the end, same placement as TaskList's inline add.

### AgentCard
One agent's status at a glance, carrying its **department** colour the same way `MetricCard` carries a domain colour ("Intensity by theme" above applies the same way). Shows: status (idle, running, paused, error — a status badge, never colour alone), current step while running, last/next run, and one key metric. Cards group under a department heading; a department with no agents yet is omitted rather than shown empty.

### Notification bell
A header icon with a small unread-count badge, opening a dropdown of recent notifications (title, body, relative time). Opening it does not silently mark everything read — each notification is marked read individually (tap/click), so the badge only clears for what was actually seen.

### Approvals inbox
`/agents/approvals`: level-3 actions waiting on the owner, in **Pending** and **History** tabs. Each row shows the agent, action type, summary and when it was requested. A pending row shows **Approve**, **Reject** and, only when the action type has a payload schema, **Edit**.
- **Expiry:** the countdown ("Expires in 2h 14m", exact time on hover) runs from the server's `seconds_remaining`, never from the device clock, on one shared ticker for the whole page (per second only under an hour). At zero it shows "Expiring…" and, after a short delay, refetches (at most three tries; the regular poll is the fallback); the server's answer moves the row to History. The buttons are never hidden on the client's say-so: a late decision gets the server's 409, shown as a toast.
- **Editing:** a form generated from the action's payload schema is the default (text, number with min/max — a numeric keypad only when the field can't go negative, since iOS's has no minus key — select for an enum, checkbox for a boolean), one column on mobile and two from `sm`. Read-only fields (e.g. the target of an action) are shown disabled with "Can't be changed". Opening the editor moves focus to its first editable field; Cancel returns it to **Edit**; a failed submit (client- or server-side) focuses the first invalid field; after a decision, focus moves to the page heading as the row leaves the list. The tab follows the linked approval when it's resolved. Errors sit inline per field, with a single `role="alert"` summary on top for the count and for anything that doesn't map to a field; editing a field clears its stale server error. "Advanced: edit raw JSON" is a secondary link-style toggle, never the default. The only submit is **Approve with changes**; an untouched form is sent as a plain approval.
- **History:** status badge (text, never colour alone: approved, rejected, expired, failed), the failure reason for a failed action, an "edited" badge when the owner changed the payload, and a collapsed "Show original and approved payload" disclosure ("Unknown" when the original predates the audit trail).
- **Getting there:** every new approval creates a bell notification that opens the inbox on that row, in whichever tab it now lives, with a ring and a "from notification" badge. The **Agents** nav item (sidebar and mobile tab bar) carries a pending-count badge, announced as part of the link ("Agents, 1 pending approval"). An agent's detail page links to the inbox filtered to that agent; the filter is a chip whose clear control keeps a 44 × 44 px target.

### Mail list
Pat's classified mail (`/agents/pat`, `PatMailList`). One bordered row per message: sender address and relative time on top, the short summary, then a badge row — the **category** as an outline badge in the colour of the area it feeds (important → mail violet, admin → money teal, jobs → business orange, scheduling → agenda blue, travel → weather slate, promotions/other → neutral system grey), always with the category name as text; a secondary **review** badge only when it matters ("Reviewed by local model", "Low confidence · model failed", "Low confidence · no model review" — nothing when the rules were confident); one outline badge per extracted date; a neutral "For Casio" badge when the mail has a routing target (it says who it's for, never "sent"). Extracted tasks follow as a short bulleted list. Below them, the draft state: a pending draft is a link ("Draft waiting for approval — review", 44 px tall) to its row in the approvals inbox; any other state is a secondary badge ("Draft saved in Gmail", "Draft rejected", …). Above the list, a horizontally scrolling row of category filter buttons (`aria-pressed`, 44 px tall, inside a `fieldset` with a visually hidden legend). Summaries are plain text from the API, never HTML — the mail body itself never reaches the frontend (ADR 0015).

### Applications and offers
Florentino's pipeline (`/applications`, `/applications/$applicationId`, and the **Offers / Your requirements / CV** sections of `/agents/florentino`).
- **Status badges:** outline badge with the status as text, never colour alone — saved and ghosted neutral system grey, applied agenda blue, interview tasks amber, offer habits green, rejected business orange.
- **Lists:** one bordered row per application (role, status badge, then company and "updated …"); the whole row is the link, at least 44 px tall. Above it, the same `fieldset` of filter buttons as the mail list (`aria-pressed`, 44 px) plus a labelled company search field, and a one-line summary ("N applications · 33% response rate").
- **Offers:** a row shows the title, an outline score badge with its band as text ("75 · high fit"), a secondary status badge, the company/location/source line, then the explanation as plain text ("Matches: …", "Missing: …", and why a filter failed). Actions are buttons: **Track application** (primary), **Shortlist**, **Discard**. A tracked offer shows "In your applications" instead.
- **Detail:** a status `select` and notes in one form with a single **Save changes**; then the **Company brief** (facts as a list, then news points — category badge, date, Florentino's sentence, and the headline and source as a link); with no news it says so ("No relevant news found in the last 90 days."), never a filler. Then the **Preparation pack**: cover letter as pre-wrapped text with **Copy cover letter**, the common questions as a `dl`, and "Apply on the company's site". Delete is a two-step button (**Delete application** → **Confirm delete**).
- **External links** (offers, news, apply): only `http(s)` URLs are rendered, always `target="_blank" rel="noopener noreferrer"` with a visually hidden "(opens in a new tab)".
- **CV:** plain text only, pasted or loaded from a `.txt`/`.md` file in the browser; once saved, only its filename, size and date are shown — the text never comes back.

### Check-in card
Mourinho's question of the day on Today ("Check-in with Mourinho", superuser only): a card with a business-orange border, the question as text, then either a textarea labelled by the question with **Save answer** (and a one-line privacy note), or the saved answer with **Edit answer**. A new day remounts the form empty.

### Content plan
Mourinho's weekly plan (`/agents/mourinho`): one bordered card per slot. The card shows the weekday, date and time, an outline format badge in business orange, a secondary status badge and the topic. Below that is an editable draft textarea, then the failed knowledge-base checks as a small destructive-coloured list, or "Passes the knowledge-base checks.". The actions are buttons, all 44 px: **Save draft** (enabled only when changed), **Copy**, **Mark ready** and **Skip**. Publishing is a `details` disclosure ("I posted it — log the link and metrics") holding the post link and three numeric fields. The page states plainly that Mourinho never posts.

### Skeleton states
Every component that loads data shows a skeleton with the same layout while loading. The deployed backend may take time to wake up, so loading states are a first-class part of the design, not an afterthought.

### Empty and error states
Every list and card has a friendly empty state ("No events today") and a clear error state with a retry action.

## 4. Navigation and layout

- **Mobile:** fixed bottom tab bar with three permanent destinations plus a **More** button that opens the full nav as a sheet (see ADR 0004 for why only three, and why More reuses the sidebar rather than being its own component). Large touch targets (minimum 44 × 44 px). Respect iPhone safe areas (`env(safe-area-inset-bottom)`).
- **Desktop:** sidebar navigation; content in a responsive grid of cards.
- One primary action per screen (e.g. "Add task"), easy to reach with the thumb on mobile.

## 5. The "Today" screen

Top to bottom:
1. **Greeting** based on the time of day, with the date.
2. **ContextCards** — only when something relevant exists (upcoming event, overdue tasks, special day).
3. **Weather** card.
4. **Pulse** — a row/grid of MetricCards (tasks done, next event, unread important mail, habit streak).
5. **Today's focus** — the TaskList filtered to today and overdue items, with inline add.
6. **Agenda preview** — the next events of the day.
7. **Mail preview** — important unread messages.

## 6. Motion

- Subtle and purposeful: fade/slide on page transitions, animated count-up for metric values, smooth checkbox completion, animated theme toggle.
- Durations between 150 and 300 ms; no bouncing or long animations.
- Respect `prefers-reduced-motion`: disable non-essential animation when the user requests it.

## 7. Accessibility

- Text contrast meets WCAG AA in both themes.
- Colour is never the only carrier of meaning (pair it with text or icons).
- All interactive elements are keyboard accessible and have visible focus states.

## 8. Future patterns

- **Proactive ContextCards from the calendar:** trips (destination weather, packing checklist), exams and deadlines (countdown, preparation tasks). Start with simple deterministic rules; later, generated by Nexo's own agent.
- **Weekly review ("Plans"):** progress ring for the week, completed vs planned tasks, habits summary, goals split into personal and professional.
- **Weekly charts:** habits, tasks completed and, later, Vinted sales and finances.
